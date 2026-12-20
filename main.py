from contextlib import closing
import time
import collector
import database

def main():

    try:
        cycle = 0
        print("Getting machine details...")
        database.init_db()
        hardware_info = collector.get_hardware_info()

        with closing(database.openDB()) as connection:
            machine_id = database.get_or_create_machine(connection, hardware_info)
        
        while True:
            print("Working...")
            
            try:
                with closing(database.openDB()) as connection:
                    reading = collector.get_reading()
                    database.save_reading(connection, machine_id, reading)

                    cycle += 1
                    print(f"Cycle {cycle} complete")
            except Exception as error:
                print(f"Read/write exception: {error}")
            time.sleep(59) # 60 with interval=1.0 in cpu_percent

    # CTRL + C
    except KeyboardInterrupt:
        print("Job completed.")

if __name__ == "__main__":
    main()