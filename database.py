import sqlite3
from pathlib import Path
from contextlib import closing
import collector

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

        
if __name__ == "__main__":
    init_db()

    with closing(openDB()) as connection:
        machine_id = get_or_create_machine(
            connection,
            collector.get_hardware_info()
        )

        print(f"Machine ID: {machine_id}")