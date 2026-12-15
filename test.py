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

def get_mem_name():
    raw = subprocess.run(["powershell", "-Command", "(Get-CimInstance Win32_PhysicalMemory).SMBIOSMemoryType"], capture_output=True, text=True)
    raw = int(raw.stdout.strip().split()[0])
    typeOfMem = memory_dict.get(raw)
    return typeOfMem

# SHOULD ONLY FETCH THIS ONCE
cpu_name = (cpuinfo.get_cpu_info()['brand_raw'])
mem_name = get_mem_name()

# CPU VARIABLES
# cpu_name = getCpuName()
cpu_freq = psutil.cpu_freq(percpu=False)
cpu_percent = psutil.cpu_percent(interval=1.0, percpu=False)

# MEM VARIABLES
mem = psutil.virtual_memory()

# CPU INFO
print("CPU:", cpu_name)
print("Physical cores:", psutil.cpu_count(logical=False))
print("Logical cores:", psutil.cpu_count(logical=True))

# CPU UTIL
print("Utilization: " + str(cpu_percent) + "%")
print("Current frequency:", round(cpu_freq.current, 2), "MHz")

print("\n")

# MEM UTIL
print("Memory:", mem_name)
print("Utilization: " + str(mem.percent) + "%")
print("Total:", round(mem.total/1024**3, 2), "GB")
print("Available:", round(mem.available/1024**3, 2), "GB")
print("Used:", round(mem.used/1024**3, 2), "GB")


