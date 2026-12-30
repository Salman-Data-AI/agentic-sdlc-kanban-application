# Scripts guide

This folder contains the Docker start and stop scripts for macOS, Windows, and
Linux. The shell scripts are shared by macOS and Linux; the PowerShell scripts
are for Windows.

The scripts should locate the repository root relative to their own path and
run Docker Compose from that directory. Keep platform-specific behavior
limited to the wrapper scripts; define the service in the root
`docker-compose.yml`.