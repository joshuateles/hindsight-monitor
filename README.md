# hindsight-monitor
Hindsight Monitor is a Python-based system monitoring application designed to collect, store, and review historical computer performance statistics.

Task Manager only shows current performance, hindsight will show historical performance data on a given machine.

**All data stays on your computer. Nothing is uploaded.**

## Features
### Current
- Records CPU, memory and top programs once a minute
- Groups processes by name, so many little instances of one processes properly show as one entry
- Saves everything to a local SQLite database
- Identifies your machine with an anonymous hashed ID
- Rewind to a moment

### Planned
- Compare two readings
- Automatic cleanup of old data
- Desktop GUI
- Browse previous system readings
- View processes with readings
- Configurable monitoring interval
- Start and stop monitoring controls
- Export historical data to CSV
- Export historical data to JSON
- Clear historical data
- Application settings
- Live CPU utilization display
- Live memory utilization display
- Historical CPU and memory graphs
- Improved error handling and logging

## Getting started

Until the GUI is built, Hindsight runs from the command line.
Requires Windows 10 or 11 and Python 3 (developed and tested on 3.15).

1. Clone the repo and open its folder.
2. Install the dependencies: `python -m pip install -r requirements.txt`
3. Start recording: `python main.py`
4. Press Ctrl+C to stop.

Readings are saved to `data/hindsight.db` next to the code.
