"""
Hindsight Resource Monitor For Windows

Description:
    Collects hardware information and system performance
    metrics, including CPU utilization, memory utilization, and
    top memory-consuming processes.

Features:
    - Retrieves CPU model and core information.
    - Identifies installed memory type and total capacity.
    - Collects CPU and memory utilization readings.
    - Identifies the top five processes by memory consumption.
    - Generates UTC timestamps for system readings.

Dependencies:
    - psutil
    - py-cpuinfo
    - subprocess (standard library)
    - datetime (standard library)

Author:
    Joshua Teles
"""

import psutil
import winreg
import hashlib
import cpuinfo
import subprocess   
import datetime



# ---------------------------
#       HARDWARE INFO
# ---------------------------

# Used in get_mem_type(), translates output from shell to type of memory
memory_dict = {
    0: "Unknown",
    24: "DDR3",
    26: "DDR4",
    34: "DDR5",
    35: "LPDDR5"
}

def get_machine_guid() -> str:
    key_path = r"SOFTWARE\Microsoft\Cryptography"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
        machine_guid, _ = winreg.QueryValueEx(key, "MachineGuid")
    digest = hashlib.sha256(machine_guid.encode()).hexdigest()
    return digest

# Asks shell for memory type
def get_mem_type() -> str:
    """
    Retrieves the installed system memory type using Windows CIM.

    Executes a PowerShell command to query the SMBIOSMemoryType
    property of Win32_PhysicalMemory.

    The returned SMBIOS memory type identifier is translated
    into a human-readable memory type using memory_dict.

    Returns:
        str: Memory type (e.g., DDR3, DDR4, DDR5, LPDDR5).
             Returns "Unknown" if retrieval or conversion fails.
    """
    raw = subprocess.run(
        ["powershell", "-Command",
         "(Get-CimInstance Win32_PhysicalMemory).SMBIOSMemoryType"],
        capture_output=True,
        text=True
    )

    # Exit early if returncode is NOT 0
    if raw.returncode != 0:
        return "Unknown"

    # Try to compare to dict to get type
    try:
        mem_type = int(raw.stdout.strip().split()[0])
        return memory_dict.get(mem_type, "Unknown")
    except (ValueError, IndexError):
        return "Unknown"

def get_hardware_info() -> dict:
    """
    Collects static hardware information.

    Retrieves CPU model, core counts, nominal CPU frequency,
    installed memory type, and total physical memory capacity.

    Returns:
        dict: A dictionary containing hardware information organized
              into CPU and memory sections.

    Structure:
        {
            "cpu": {
                "name": str,
                "physical_cores": int,
                "logical_cores": int,
                "frequency": float | None
            },
            "memory": {
                "type": str,
                "total": float
            }
        }
    """

    # MACHINE
    machine_guid = get_machine_guid()

    # CPU
    cpu_name = (cpuinfo.get_cpu_info()['brand_raw'])
    base_frequency_mhz = psutil.cpu_freq(percpu=False)

    # MEMORY
    mem_type = get_mem_type()

    hardware_info = {
        "machine_guid": machine_guid,
        "cpu": {
            "name": cpu_name,
            "physical_cores": psutil.cpu_count(logical=False),
            "logical_cores": psutil.cpu_count(logical=True),
            "frequency": (
                            round(base_frequency_mhz.current, 2)
                            if base_frequency_mhz else None
                         )
        },
        "memory": {
            "type": mem_type,
            "total": round(psutil.virtual_memory().total / 1024**3, 2)
        }
    }

    return hardware_info


# ---------------------------
#           READINGS
# ---------------------------
def get_time() -> str:
    """
    Generates a UTC timestamp for a system performance reading.

    Returns:
        str: Timestamp formatted as YYYY-MM-DD HH:MM:SS UTC.
    """
    logged_time = datetime.datetime.now(
        datetime.timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S UTC")

    return logged_time


def get_processes() -> list:
    """
    Retrieves running processes and sorts them by memory utilization.

    Uses psutil.process_iter() to enumerate running processes and
    retrieve their PID, name, and memory utilization.

    Processes are sorted in descending order of memory utilization.

    Returns:
        list: Sorted list of process dictionaries, with the highest
              memory-consuming processes appearing first.
    """

    proc_list = []

    # make an iterable of processes
    for proc in psutil.process_iter(['pid', 'name', 'memory_percent']):
        proc_list.append(proc.info) # save as iterable via .info

    # Return sorted list of processes by memory util in desc order
    return sorted(
        proc_list,
        key=lambda x: x['memory_percent'] or 0,
        reverse=True
    )


def get_reading() -> dict:
    """
    Collects a snapshot of current system performance metrics.

    Retrieves:
        - UTC timestamp
        - CPU utilization
        - Memory utilization
        - Available memory
        - Used memory
        - Top five memory-consuming processes

    Returns:
        dict: A structured system performance snapshot.

    Structure:
        {
            "time": str,
            "cpu": {
                "utilization": float
            },
            "memory": {
                "utilization": float,
                "available": float,
                "used": float
            },
            "processes": list
        }
    """

    # get time for reading
    time = get_time()

    # CPU
    cpu_percent = psutil.cpu_percent(interval=1.0, percpu=False)    # cpu utilization

    # MEMORY
    mem = psutil.virtual_memory()

    # PROCESSES
    proc_list = get_processes()

    # organize reading
    reading = {
        "time": time,
        "cpu": {
            "utilization": cpu_percent
        },
        "memory": {
            "utilization": mem.percent,
            "available": round(mem.available / 1024**3, 2),
            "used": round(mem.used / 1024**3, 2)
        },
        "processes": proc_list[:5]
    }

    return reading


# ---------------------------
#       PRINT FUNCTIONS
# ---------------------------

def print_section(title, data, units) -> None:
    """
    Prints a formatted section of system information.

    Iterates through a dictionary and prints each key-value pair.
    Dictionary keys are converted into human-readable labels.

    Args:
        title (str): Section heading.
        data (dict): Dictionary containing information to display.
        units (dict): Mapping of dictionary keys to their display units.

    Returns:
        None
    """
    print(f"\n{title}")
    print("-" * 30)

    for key, value in data.items():
        unit = units.get(key, "")
        print(f"{key.replace('_', ' ').title()}: {value}{unit}")


def print_processes(processes) -> None:
    """
    Displays the top five processes by memory utilization.

    Prints each process's name, PID, and memory consumption.

    Args:
        processes (list): List of process dictionaries sorted by
                          descending memory utilization.

    Returns:
        None
    """
    print("\nTOP 5 PROCESSES")
    print("-" * 50)

    for proc in processes:
        print(
            f"{proc['name']:<25} "
            f"PID: {proc['pid']:<8} "
            f"Memory: {(proc['memory_percent'] or 0.0):.2f}%"
        )


# ---------------------------
#        ENTRY POINT
# ---------------------------

if __name__ == "__main__":
    hardware_info = get_hardware_info()
    reading = get_reading()

    print_section("CPU PERFORMANCE", reading["cpu"], {
        "utilization": "%",
        "frequency": " MHz"
    })

    print_section("CPU INFO", hardware_info["cpu"], {
        "utilization": "%",
        "frequency": " MHz"
    })

    print_section("MEMORY PERFORMANCE", reading["memory"], {
        "utilization": "%",
        "available": " GB",
        "used": " GB"
    })

    print_section("MEMORY INFO", hardware_info["memory"], {
        "total": " GB"
    })

    print_processes(reading["processes"])