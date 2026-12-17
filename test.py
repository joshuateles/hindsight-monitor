import psutil
import cpuinfo
import subprocess

memory_dict = {
    0: "Unknown",
    24: "DDR3",
    26: "DDR4",
    34: "DDR5",
    35: "LPDDR5"
}


def get_mem_name() -> str:
    raw = subprocess.run(
        ["powershell", "-Command",
         "(Get-CimInstance Win32_PhysicalMemory).SMBIOSMemoryType"],
        capture_output=True,
        text=True
    )

    if raw.returncode != 0:
        return "Unknown"

    # compare to dict to get type
    try:
        mem_type = int(raw.stdout.strip().split()[0])
        return memory_dict.get(mem_type, "Unknown")
    except (ValueError, IndexError):
        return "Unknown"

def get_reading():
    pass

def get_hardware_info():
    pass

def get_system_info() -> dict:
    # Collect CPU information
    cpu_name = (cpuinfo.get_cpu_info()['brand_raw'])
    cpu_freq = psutil.cpu_freq(percpu=False)
    cpu_percent = psutil.cpu_percent(interval=1.0, percpu=False)

    # Collect memory information
    mem_name = get_mem_name()
    mem = psutil.virtual_memory()

    # Collect process information
    proc_list = []

    # make an iterable of processes
    for proc in psutil.process_iter(['pid', 'name', 'memory_percent']):
        proc_list.append(proc.info) # save as iterable via .info

    # sort list of processes by memory util in desc order
    sorted_proc = sorted(
        proc_list,
        key=lambda x: x['memory_percent'] or 0,
        reverse=True
    )

    system_info = {
        "cpu": {
            "name": cpu_name,
            "physical_cores": psutil.cpu_count(logical=False),
            "logical_cores": psutil.cpu_count(logical=True),
            "utilization": cpu_percent,
            "frequency": (
                round(cpu_freq.current, 2)
                if cpu_freq else None
            )
        },
        "memory": {
            "type": mem_name,
            "utilization": mem.percent,
            "total": round(mem.total / 1024**3, 2),
            "available": round(mem.available / 1024**3, 2),
            "used": round(mem.used / 1024**3, 2)
        },
        "processes": sorted_proc[:5]
    }    

    return system_info

# print section
def print_section(title, data, units) -> None:
    print(f"\n{title}")
    print("-" * 30)

    for key, value in data.items():
        unit = units.get(key, "")
        print(f"{key.replace('_', ' ').title()}: {value}{unit}")

# PRINT PROCESSES
def print_processes(processes) -> None:
    print("\nTOP 5 PROCESSES")
    print("-" * 50)

    for proc in processes:
        print(
            f"{proc['name']:<25} "
            f"PID: {proc['pid']:<8} "
            f"Memory: {(proc['memory_percent'] or 0.0):.2f}%"
        )

if __name__ == "__main__":
    system_info = get_system_info()

    print_section("CPU INFO", system_info["cpu"], {
        "utilization": "%",
        "frequency": " MHz"
    })

    print_section("MEMORY INFO", system_info["memory"], {
        "utilization": "%",
        "total": " GB",
        "available": " GB",
        "used": " GB"
    })

    print_processes(system_info["processes"])