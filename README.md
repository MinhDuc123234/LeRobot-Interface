# SkyNex — Windows development preview

SkyNex is a local Windows interface for working with supported LeRobot robots.
This repository contains the application source and installation configuration;
model weights, robot calibration, credentials and local user data are not included.

Remote Control is currently a discovery preview. Machine A can advertise a
signal and Machine B can search for it; pairing, saved-device authentication,
remote robot control and remote camera streaming are not implemented. Discovery
between two physical computers has not yet been verified.

## Install on Windows

1. Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Obtain this repository from its owner. Once hosted on GitHub, clone it with
   the repository URL supplied by the owner:

   ```powershell
   git clone <REPOSITORY_URL>
   cd <REPOSITORY_FOLDER>
   ```

3. Run `Cai_Hoac_CapNhat_SkyNex.cmd` and choose NVIDIA GPU or CPU. The first
   installation requires internet access and downloads Python 3.12 and the
   dependencies. The NVIDIA option requires a compatible CUDA 13.0 driver.
4. Open a new CMD or PowerShell window and run:

   ```powershell
   skynex
   ```

SkyNex opens a local browser interface. Keep the terminal open; press Ctrl+C
there to stop the server.

## Update after a code change

In the cloned repository, first stop SkyNex and then run:

```powershell
git pull
.\Cai_Hoac_CapNhat_SkyNex.cmd
```

Choose the same CPU or GPU option as before. Reinstalling is required because
`git pull` updates the source, not the copy installed by `uv tool`. Then open
a new terminal and run `skynex` again.

## Data and compatibility

SkyNex stores application data in `%LOCALAPPDATA%\SkyNex` by default. Existing
models and calibration from another installation are not copied automatically.
Use the UI to import models and configure/calibrate the robot. A checkpoint's
dimensions alone do not prove compatibility or safe motion on a robot.

Before publishing, review source and asset provenance and third-party license
obligations. No project license has been selected in this repository yet.
