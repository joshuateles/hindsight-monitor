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

def fetch_reading(connection, when):
    row = fetch_nearest_reading(connection, when)

    if row is None:
        return None
    else:
        processes = fetch_processes(connection, row)

        return {"reading": row, "processes": processes}

# Idea for later: could cleanup data more than a month old by taking the daily best and worst and then average
# SELECT date(recorded_at) AS day,
#        MIN(cpu_utilization), MAX(cpu_utilization), AVG(cpu_utilization)
# FROM readings
# WHERE recorded_at < ?
# GROUP BY date(recorded_at)

if __name__ == "__main__":

    # TEST CODE 
    with closing(openDB()) as connection:
        print(fetch_reading(connection, "2026-12-22 02:22:46"))
        print(fetch_reading(connection, "3000-01-01 00:00:00"))