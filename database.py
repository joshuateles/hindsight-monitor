import sqlite3
from pathlib import Path
from contextlib import closing

DB_FOLDER = Path(__file__).parent / "data"
DB_PATH = DB_FOLDER / "hindsight.db"

def openDB() -> sqlite3.Connection:
    """Open the database with foreign keys enforced."""
    DB_FOLDER.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys = ON;")
    connection.row_factory = sqlite3.Row

    return connection

def init_db() -> None:
    createMachine =  """
                CREATE TABLE IF NOT EXISTS
                machine(
                        machine_id INTEGER PRIMARY KEY NOT NULL, 
                        machine_guid TEXT NOT NULL UNIQUE,
                        hostname TEXT,
                        cpu_name TEXT, 
                        physical_cores INTEGER, 
                        logical_cores INTEGER, 
                        base_frequency_mhz FLOAT, 
                        mem_type TEXT, 
                        mem_total_gb FLOAT
                    );
                """

    createReadings =  """
                CREATE TABLE IF NOT EXISTS
                readings(
                        reading_id INTEGER PRIMARY KEY NOT NULL,
                        machine_id INTEGER NOT NULL,
                        recorded_at TEXT NOT NULL,
                        cpu_utilization FLOAT,
                        mem_utilization FLOAT,
                        mem_available_gb FLOAT,
                        mem_used_gb FLOAT,

                        FOREIGN KEY (machine_id)
                        REFERENCES machine(machine_id)
                        );            
                """

    createProcesses =  """
                CREATE TABLE IF NOT EXISTS
                reading_processes(
                    reading_id INTEGER NOT NULL,
                    proc_rank INTEGER NOT NULL,
                    instance_count INTEGER,
                    name TEXT,
                    memory_percent FLOAT,

                    PRIMARY KEY (reading_id, proc_rank),

                    FOREIGN KEY (reading_id)
                    REFERENCES readings(reading_id)
                );
                """

    with closing(openDB()) as connection:
        cursor = connection.cursor()
        cursor.execute(createMachine)
        cursor.execute(createReadings)
        cursor.execute(createProcesses)
        connection.commit()

def get_or_create_machine(connection, hardware_info) -> int:
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT machine_id
        FROM machine
        WHERE machine_guid = ?
        """,
        (hardware_info["machine_guid"],)
    )

    row = cursor.fetchone()
    
    if row:
        # There exists a machine that matches hardware_info["machine_guid"]
        # retrieve its machine_id.
        return row["machine_id"]
    else:
        # There does not exist a machine that matches our guid
        # insert new machine
        cursor.execute(
            """
            INSERT INTO machine (
                machine_guid,
                hostname,
                cpu_name,
                physical_cores,
                logical_cores,
                base_frequency_mhz,
                mem_type,
                mem_total_gb
            )
            VALUES (
                :machine_guid,
                :hostname,
                :cpu_name,
                :physical_cores,
                :logical_cores,
                :base_frequency_mhz,
                :mem_type,
                :mem_total_gb
            )
            """,
            hardware_info
        )
        
        connection.commit()

        # return machine_id
        return cursor.lastrowid

def save_reading(connection, machine_id, reading):
    cursor = connection.cursor()

    # INSERT INTO readings
    cursor.execute(
        """
        INSERT INTO readings(
            machine_id,
            recorded_at,
            cpu_utilization,
            mem_utilization,
            mem_available_gb,
            mem_used_gb
        )
        VALUES (
            :machine_id,
            :recorded_at,
            :cpu_utilization,
            :mem_utilization,
            :mem_available_gb,
            :mem_used_gb
        )
        """,
        {
            "machine_id": machine_id,
            "recorded_at": reading["time"],
            "cpu_utilization": reading["cpu"]["utilization"],
            "mem_utilization": reading["memory"]["utilization"],
            "mem_available_gb": reading["memory"]["available"],
            "mem_used_gb": reading["memory"]["used"],
        }
    )

    # get reading_id
    reading_id = cursor.lastrowid

    rank = 1
    for proc in reading["processes"]:
        cursor.execute(
            """
            INSERT INTO reading_processes
                (reading_id, proc_rank, instance_count, name, memory_percent)
            VALUES (?, ?, ?, ?, ?)
            """,
            (reading_id, rank, proc["instance_count"], proc["name"], proc["memory_percent"])
        )
        rank += 1

    # commit
    connection.commit()

def fetch_nearest_reading(connection, when) -> sqlite3.Row:
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT reading_id, 
                machine_id, 
                recorded_at, 
                cpu_utilization,
                mem_utilization, 
                mem_available_gb, 
                mem_used_gb
        FROM readings
        WHERE ABS( strftime('%s', recorded_at) - strftime('%s', :target) ) < 180
        ORDER BY ABS( strftime('%s', recorded_at) - strftime('%s', :target) )
        LIMIT 1;
        """, 
        {"target": when}
    )   

    return cursor.fetchone()


def fetch_processes(connection, row):
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT proc_rank, instance_count, name, memory_percent
        FROM reading_processes
        WHERE reading_id = :reading_id
        ORDER BY proc_rank;
        """,
        {"reading_id": row["reading_id"]}
    )

    return cursor.fetchall()

def fetch_reading(connection, when) -> dict:
    row = fetch_nearest_reading(connection, when)

    if row is None:
        return None
    else:
        processes = fetch_processes(connection, row)

        return {"reading": row, "processes": processes}

def fetch_time_range(connection) -> list:
    # FOR TESTING, GRAB MIX AND MAX

    cursor = connection.cursor()

    cursor.execute(
        """SELECT MIN(recorded_at), MAX(recorded_at) FROM readings;"""
    )

    return cursor.fetchone()


def compare_readings(connection, when_a, when_b) -> dict:
    """
    Compare the readings nearest two times.

    Returns a dict with "reading1", "reading2" and "changes".

    "changes" holds the CPU and memory differences, programs that
    entered or dropped out of the top five, and memory and instance
    changes for programs in both. It is None if either time has
    no reading.

    """

    # FETCH READINGS
    reading_a = fetch_reading(connection, when_a)
    reading_b = fetch_reading(connection, when_b)

    # IF either time has NO reading.
    if reading_a is None or reading_b is None:
        return {"reading1": reading_a, "reading2": reading_b, "changes": None}

    # FIND CHANGES IN CPU AND MEMORY
    row_a, row_b = reading_a["reading"], reading_b["reading"]
    change_in_cpu = round(row_b["cpu_utilization"] - row_a["cpu_utilization"], 2)
    change_in_mem = round(row_b["mem_utilization"] - row_a["mem_utilization"], 2)

    # GET THE PROCESS BY "NAME": MEM_UTIL
    procs_in_a = {proc["name"]: proc["memory_percent"] for proc in reading_a["processes"]} # READING A
    procs_in_b = {proc["name"]: proc["memory_percent"] for proc in reading_b["processes"]} # READING B

    # COUNT THE NUM OF INSTANCES
    counts_a = {proc["name"]: proc["instance_count"] for proc in reading_a["processes"]}
    counts_b = {proc["name"]: proc["instance_count"] for proc in reading_b["processes"]}

    # USE SET OPERATIONS TO OBTAIN dropped, entered, AND in_both
    dropped = procs_in_a.keys() - procs_in_b.keys()
    entered = procs_in_b.keys() - procs_in_a.keys()
    in_both = procs_in_a.keys() & procs_in_b.keys()

    # find changes in mum_util PER process in both sets
    procs_memory_changes = {}

    # find changes in instance count per process in both sets
    instance_changes = {}
    for name in in_both:
        procs_memory_changes[name] = round(procs_in_b[name] - procs_in_a[name], 2)
        instance_changes[name] = counts_b[name] - counts_a[name]

    return {
            "reading1": reading_a, 
            "reading2": reading_b, 
            "changes":  {
                            "cpu": change_in_cpu,
                            "memory": change_in_mem,
                            "entered": entered,
                            "dropped": dropped,
                            "in_both": procs_memory_changes,
                            "instances": instance_changes
                        }
            }

def summarize(result) -> str:
    if result["changes"] is None:
        return "No reading found for one or both times."

    output = ""
    memory = result["changes"]["memory"]
    cpu = result["changes"]["cpu"]
    entered = result["changes"]["entered"]
    processes = result["reading2"]["processes"]


    # 1. memory sentence
    if memory > 0:
        output += f"Reading 2 memory use was {memory} percentage points higher than Reading 1."
    elif memory == 0:
        output += "Memory use did not change."
    else:
        output += f"Reading 2 memory use was {abs(memory)} percentage points lower than Reading 1."
    output += " "
        
    # 2. CPU sentence
    if cpu > 0:
        # READING B CPU UTIL INCREASED
        output += f"Reading 2 CPU use was {cpu} percentage points higher than Reading 1."
    elif cpu == 0:
        # CPU UTIL STAYED THE SAME
        output += "CPU use did not change."
    else:
        # READING B CPU UTIL DECREASED
        output += f"Reading 2 CPU use was {abs(cpu)} percentage points lower than Reading 1."

    # 3. entered program(s), or else reading B's top program
    if entered:
        output += " " + ", ".join(sorted(entered)) + " entered the top five."
    elif processes:
        top = processes[0]
        output += f" No new programs entered the top five; {top['name']} used the most memory ({top['memory_percent']}%)."

    return output

def print_reading(reading):
    """Print one reading and its top programs."""
    row = reading["reading"]

    print(f"Reading from {row['recorded_at']}:")
    print(f"CPU utilization: {row['cpu_utilization']}%")
    print(f"Memory utilization: {row['mem_utilization']}%")
    print("Top Five Programs:")
    for proc in reading["processes"]:
        print(f" * {proc['name']}: {proc['memory_percent']}%")

def compare(connection, when_a, when_b):
    stats = compare_readings(connection, when_a, when_b)
    summary = summarize(stats)

    # A missing reading means there is nothing to show side by side
    if stats["changes"] is None:
        print(summary)
        return

    print_reading(stats["reading1"])
    print()
    print_reading(stats["reading2"])

    print("-----------------------------------------------------------------")
    print(f"Summary: {summary}")


def cleanup_helper():
    pass

def cleanup():
    """Automatically clean up old data"""
    pass


def get_avg():
    """Get the historical average of all data."""
    pass

# Idea for later: could cleanup data more than a month old by taking the daily best and worst and then average
# SELECT date(recorded_at) AS day,
#        MIN(cpu_utilization), MAX(cpu_utilization), AVG(cpu_utilization)
# FROM readings
# WHERE recorded_at < ?
# GROUP BY date(recorded_at)

if __name__ == "__main__":

    # TEST CODE 
    init_db()
    with closing(openDB()) as connection:
        first, last = fetch_time_range(connection)
        compare(connection, first, last)