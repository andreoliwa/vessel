# vessel

Run apps in Docker containers in your local machine.

## Diagnose an app

Run `vessel <app> diag` to save a report next to the app's compose file.
The file is named `diag-<date>-<time>.log`.
It holds container states, recent logs, the compose config, the default route, and a DNS check.
Values whose names look like credentials are hidden.
Use `--lines` to change how many log lines are kept per service.
Read the file before you share it.
