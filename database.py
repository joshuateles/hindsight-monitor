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
        return row[0]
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

def fetch_nearest_reading(connection, when) -> tuple:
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

    reading_id = row[0]

    cursor.execute(
        """
        SELECT proc_rank, instance_count, name, memory_percent
        FROM reading_processes
        WHERE reading_id = :reading_id
        ORDER BY proc_rank;
        """,
        {"reading_id": reading_id}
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
    Compares two readings within Database.

    Fetches readings by time (when_a, when_b)

    Calculate average CPU and Memory use.

    Displays the time of each reading being compared.
    Displays change in CPU and memory use.
    Displays programs that entered the top five.
    Displays programs that dropped out of the top five.
    Displays change in memory percent and instance count for programs in both.
    Displays a written summary of the above + averages.

    Variables:
        reading1 (dict)
        reading2 (dict)

    Returns:
        a dictionary containing data from each reading.
        dict = {"reading1": reading1, "reading2": reading2}
    """

    # FETCH READINGS
    reading_a = fetch_reading(connection, when_a)
    reading_b = fetch_reading(connection, when_b)

    if reading_a is None or reading_b is None:
        return {"reading1": reading_a, "reading2": reading_b, "changes": None}

    # FIND CHANGES IN CPU AND MEMORY
    cpu_a, cpu_b = reading_a["reading"][3], reading_b["reading"][3]
    mem_a, mem_b = reading_a["reading"][4], reading_b["reading"][4]
    change_in_cpu = round(cpu_b - cpu_a, 2)
    change_in_mem = round(mem_b - mem_a, 2)

    # FIND PROCESSES (proc[2] is the name of the process, proc[3] is mem_util)

    # GET ONLY THE NAMES
    proc_names_a = {proc[2] for proc in reading_a["processes"]}   # set
    proc_names_b = {proc[2] for proc in reading_b["processes"]}   # set

    # GET THE PROCESS BY "NAME": MEM_UTIL
    procs_in_a = {proc[2]: proc[3] for proc in reading_a["processes"]} # READING A
    procs_in_b = {proc[2]: proc[3] for proc in reading_b["processes"]} # READING B

    # COUNT THE NUM OF INSTANCES
    counts_a = {proc[2]: proc[1] for proc in reading_a["processes"]}
    counts_b = {proc[2]: proc[1] for proc in reading_b["processes"]}

    # USE SET OPERATIONS TO OBTAIN dropped, entered, AND in_both
    dropped = proc_names_a - proc_names_b
    entered = proc_names_b - proc_names_a
    in_both = proc_names_a & proc_names_b

    # find changes in mum_util PER process in both sets
    procs_memory_changes = {}
    for name in in_both:
        procs_memory_changes[name] = round(procs_in_b[name] - procs_in_a[name], 2)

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




# Idea for later: could cleanup data more than a month old by taking the daily best and worst and then average
# SELECT date(recorded_at) AS day,
#        MIN(cpu_utilization), MAX(cpu_utilization), AVG(cpu_utilization)
# FROM readings
# WHERE recorded_at < ?
# GROUP BY date(recorded_at)

if __name__ == "__main__":

    # TEST CODE 
    with closing(openDB()) as connection:
        print(fetch_reading(connection, "2026-12-22 02:22:46")) # should be valid
        print(fetch_reading(connection, "3000-01-01 00:00:00")) # should return None
        first, last = fetch_time_range(connection)
        print(compare_readings(connection, first, last))
        print("changes")
        print(compare_readings(connection, first, last)["changes"])
        