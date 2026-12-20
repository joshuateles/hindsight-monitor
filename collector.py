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
    - winreg (standard library, Windows only)
    - hashlib (standard library)
    - platform (standard library)
    - subprocess (standard library)
    - datetime (standard library)

Author:
    Joshua Teles
"""

import psutil
import winreg
import hashlib
import platform
import cpuinfo
import subprocess   
import datetime

# How many processes to keep each reading
TOP_PROCESS_COUNT = 5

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
    """
    Builds an anonymous identifier for this computer.

    Reads the Windows MachineGuid from the registry and returns its
    SHA-256 hash, so the raw GUID is never stored. If the registry
    cannot be read, the computer's hostname is hashed instead.

    Returns:
        str: 64-character hexadecimal hash.
    """
    key_path = r"SOFTWARE\Microsoft\Cryptography"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            machine_guid, _ = winreg.QueryValueEx(key, "MachineGuid")
    except OSError as error:
        print(f"machine_guid fetch failed due to {error}")
        machine_guid = platform.node()

    return hashlib.sha256(machine_guid.encode()).hexdigest()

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

    Retrieves the machine identifier, hostname, CPU model, core
    counts, nominal CPU frequency, installed memory type, and total
    physical memory capacity.

    The keys match the column names of the machine table, so the
    dictionary can be saved to the database directly.

    Returns:
        dict: A flat dictionary of hardware information.

    Structure:
        {
            "machine_guid": str,
            "hostname": str,
            "cpu_name": str,
            "physical_cores": int,
            "logical_cores": int,
            "base_frequency_mhz": float | None,
            "mem_type": str,
            "mem_total_gb": float
        }
    """

    # CPU
    cpu_name = cpuinfo.get_cpu_info()['brand_raw']
    base_frequency_mhz = psutil.cpu_freq(percpu=False)

    # MEMORY
    mem_type = get_mem_type()

    hardware_info = {
        "machine_guid": get_machine_guid(),
        "hostname": platform.node(),
        "cpu_name": cpu_name,
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "base_frequency_mhz": (
            round(base_frequency_mhz.current, 2)
            if base_frequency_mhz else None
        ),
        "mem_type": mem_type,
        "mem_total_gb": round(psutil.virtual_memory().total / 1024**3, 2)
    }

    return hardware_info


# ---------------------------
#           READINGS
# ---------------------------
def get_time() -> str:
    """
    Generates a UTC timestamp for a system performance reading.

    The format has no suffix so that SQLite's date functions
    can read it. It is always UTC.

    Returns:
        str: Timestamp formatted as YYYY-MM-DD HH:MM:SS.
    """
    return datetime.datetime.now(
        datetime.timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")


def get_processes() -> list:
    """
    Groups running processes by name and sorts them by memory use.

    Many programs (Chrome, for example) run as several processes.
    Their memory is added together so each program appears once.

    Note: memory_percent counts each process's resident memory, which
    can include pages shared between processes, so combined totals
    are approximate.

    Returns:
        list: Dictionaries with name, memory_percent (combined) and
              instance_count (number of processes), sorted by
              memory_percent in descending order.
    """

    totals = {}

    for proc in psutil.process_iter(['name', 'memory_percent']):
        name = proc.info['name'] or "Unknown"
        memory = proc.info['memory_percent'] or 0.0

        # First time we see this name, start its entry at zero
        entry = totals.setdefault(name, {
            "name": name,
            "memory_percent": 0.0,
            "instance_count": 0
        })
        entry["memory_percent"] += memory   # increment by memory in found instance
        entry["instance_count"] += 1        # increment by # of instances found

    # Sort by combined memory use, biggest first
    ranked = sorted(
        totals.values(),
        key=lambda p: p["memory_percent"],
        reverse=True
    )

    for entry in ranked:
        entry["memory_percent"] = round(entry["memory_percent"], 2)

    return ranked


def get_reading() -> dict:
    """
    Collects a snapshot of current system performance metrics.

    Retrieves:
        - UTC timestamp
        - CPU utilization
        - Memory utilization
        - Available memory
        - Used memory
        - Top programs by combined memory consumption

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
            "processes": [
                {"name": str, 
                 "memory_percent": float,
                 "instance_count": int},
                ...
            ]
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
        "processes": proc_list[:TOP_PROCESS_COUNT]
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
    Displays the top programs by combined memory utilization.

    Prints each program's name, number of running processes, and
    combined memory consumption.

    Args:
        processes (list): List of grouped process dictionaries sorted
                          by descending memory utilization.

    Returns:
        None
    """
    print(f"\nTOP {len(processes)} PROGRAMS BY MEMORY")
    print("-" * 50)

    for proc in processes:
        print(
            f"{proc['name']:<25} "
            f"Instances: {proc['instance_count']:<5} "
            f"Memory: {proc['memory_percent']:.2f}%"
        )


# ---------------------------
#        ENTRY POINT
# ---------------------------

if __name__ == "__main__":
    hardware_info = get_hardware_info()
    reading = get_reading()

    print_section("MACHINE INFO", hardware_info, {
        "base_frequency_mhz": " MHz",
        "mem_total_gb": " GB"
    })

    print_section("CPU PERFORMANCE", reading["cpu"], {
        "utilization": "%"
    })

    print_section("MEMORY PERFORMANCE", reading["memory"], {
        "utilization": "%",
        "available": " GB",
        "used": " GB"
    })

    print_processes(reading["processes"])
