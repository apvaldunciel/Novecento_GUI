# Novecento+ acquisition GUI

An open-source Python application to **configure, stream, visualise and record**
high-density EMG with the **OT Bioelettronica Novecento+** amplifier, with built-in
tools for two common experiments:

* **Force tracking with visual feedback**: offset removal, MVC normalisation and
  trapezoidal target trajectories, shown on a feedback screen for the subject.
* **Evoked potentials** (MEPs, M-waves, H-reflexes): stimulus-locked responses,
  peak-to-peak amplitudes and running averages, updated after every stimulus.

Recordings are saved as Matlab `.mat` (or Python `.pkl`) files in a simple,
documented structure. A built-in **simulator** reproduces the amplifier's data
stream, so the whole program can be tried without hardware.

![Streaming tab](docs/images/streaming.png)

> **Disclaimer.** This is independent research software. It is not affiliated
> with or endorsed by OT Bioelettronica, and it is **not a medical device**: do
> not use it for diagnosis or patient monitoring.

---

## Contents

1. [Features](#features)
2. [Installation](#installation)
3. [Connecting the Novecento+](#connecting-the-novecento)
4. [Quick start](#quick-start)
5. [User guide](#user-guide)
6. [Output file format](#output-file-format)
7. [Troubleshooting](#troubleshooting)
8. [For developers](#for-developers)
9. [License](#license)

---

## Features

| | |
|---|---|
| **Device** | TCP connection to the Novecento+ (default `169.254.1.10:23456`), automatic detection of the probes on IN1–IN10 (8 bipolar, 32/64/96 monopolar, 40 intramuscular), 16 rear-panel auxiliary channels (AUX1–4, load cells, EXT1–10), trigger BNC |
| **Setup** | Sampling frequency, per-probe electrode grid (list filtered by channel count, with channel maps), muscle label, gain, 16/24-bit resolution, high-pass filter, detection mode; AUX labels and unit scaling; force and trigger channels; analog output; save/load the configuration as JSON |
| **Streaming** | Live display of every probe (all channels stacked) and the AUX channels, decimated for display only (default 500 Hz); display-only band-pass/notch filters |
| **Recording** | Manual or fixed-duration recordings (sample-accurate auto stop), `.mat` or `.pkl`, never overwrites a file, optional TRIGGER OUT high while recording |
| **Safety net** | If the data stream stops (cable, power...), the recording in progress is **saved immediately** and a warning tells you where |
| **Force feedback** | Offset (typed or measured), MVC (typed or "Record MVC" over 5 s), trapezoidal trajectories with repetitions, **scrolling view** with the current instant in the middle, **detachable feedback window** for the subject's screen (dark grey background, full screen) |
| **Evoked potentials** | Trigger from the BNC or any AUX channel; −5…50 ms window (adjustable); notch + band-pass (zero-phase); monopolar or **virtual bipolar** channels; 4 or 6 rotating stimulus plots; running average of all channels; peak-to-peak in an adjustable window |
| **Optional data** | Probe IMU quaternions, probe counters and device accessory channels (off by default) |
| **Simulator** | Same byte stream as the real device: EMG, force, triggers and evoked responses |

---

## Installation

Choose **one** of the three options.

| Option | For whom | Needs Python? |
|---|---|---|
| [A. Standalone Windows program](#a-standalone-windows-program-no-python-needed) | Just use the program | No |
| [B. Windows with Python](#b-windows-with-python-recommended-for-researchers) | Use it and change the code | Yes (installed for you) |
| [C. Conda or pip (Windows, Linux, macOS)](#c-conda-or-pip-any-operating-system) | Anaconda users, other operating systems | Yes |

### A. Standalone Windows program (no Python needed)

1. Open the **[Releases](../../releases)** page of this repository and download
   `NovecentoGUI-windows.zip` (about 85 MB) from the latest release.
2. Unzip it anywhere you can write, e.g. `C:\NovecentoGUI` (avoid OneDrive or
   network folders: the program has many small files).
3. Double-click **`NovecentoGUI.exe`**.

Windows may warn that the program comes from an unknown publisher (the `.exe` is
not code-signed). Click **More info → Run anyway**. The first start can take a
while (see [Slow first start](#the-program-takes-long-to-start)).

### B. Windows with Python (recommended for researchers)

1. **Install Python 3.12** from <https://www.python.org/downloads/>.
   In the first installer screen, tick **"Add python.exe to PATH"**.
   (Python 3.9–3.12 all work.)
2. **Download this repository**: green **Code** button → **Download ZIP**, and
   unzip it (or `git clone` it). Avoid OneDrive folders if you can.
3. Double-click **`install_windows.bat`**. It creates a private Python
   environment (`.venv`) inside the folder and installs the packages
   (numpy, scipy, PyQt5, pyqtgraph, about 110 MB download). It takes a few
   minutes and needs internet.
4. Start the program by double-clicking **`run_novecento.bat`**.
   To try it without the amplifier, run `run_novecento.bat --simulate` from a
   command prompt in that folder.

<details>
<summary>The same steps typed in a command prompt</summary>

```bat
cd C:\path\to\novecento-gui
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py --simulate
```
</details>

### C. Conda or pip (any operating system)

**With Anaconda / Miniconda**, from an *Anaconda Prompt* in the repository folder:

```bash
conda env create -f environment.yml
conda activate novecento-gui
python main.py --simulate
```

The next times you only need `conda activate novecento-gui` and `python main.py`.

**With plain pip** (Linux / macOS, Python 3.9–3.12):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py --simulate
```

On Linux, Qt may need extra system libraries (on Ubuntu:
`sudo apt install libxcb-xinerama0 libxkbcommon-x11-0`).

> If you already have **Anaconda** with numpy, scipy, PyQt5 and pyqtgraph, you can
> skip the environment and simply run `python main.py` from an Anaconda Prompt.

---

## Connecting the Novecento+

1. Connect the Novecento+ **Ethernet** port to the PC (directly, or through a
   switch) and switch the device on.
2. The device's default address is **169.254.1.10**. A Windows PC connected
   directly with no fixed IP gets an automatic 169.254.x.x address, so both can
   talk. To check, open <http://169.254.1.10> in a browser: the device web
   page should appear.
3. Plug in the probes **before** starting streaming. The device only configures
   probes when communication starts, so after plugging a new probe, stop and
   start streaming again.
4. The first time, Windows Firewall may ask whether to allow the program on the
   network: allow it on private networks.

---

## Quick start

1. Start the program (`run_novecento.bat`, `NovecentoGUI.exe` or `python main.py`).
   Add `--simulate` to pre-select the simulator, or tick
   *Use simulated device* in the Setup tab.
2. **Setup tab** → **Connect & detect probes**. The detected probe appears on
   each input; choose the electrode grid, muscle, gain and resolution.
   Tick the AUX channels to record, choose the force channel and the trigger.
3. **Start streaming** (toolbar). The Streaming tab opens with the live signals.
4. In the **Recording** panel at the bottom: choose the folder and file name and
   press **Start recording** (optionally with a fixed duration).

---

## User guide

### 1. Setup

![Setup tab](docs/images/setup.png)

* **Device connection**: IP and port, or *Use simulated device*. The simulator
  can also replay a `.mat` file recorded with this program.
* **Acquisition**: sampling frequency (shared by all probes and AUX channels).
  The quaternions, probe counters and device accessory channels are always
  transmitted by the device but discarded unless you tick them.
* **Probes**: one row per input. *Electrode grid* lists the grids that fit the
  detected probe; its tooltip shows the channel map. *Gain* shows the input
  range and resolution for each option.
* **Auxiliary channels**: label, *scale* (your unit per Volt, e.g. N/V of your
  force amplifier) and unit. The force and trigger channels are always saved.
* **Force and trigger channels**: the trigger can be the TRIGGER BNC (digital) or
  any AUX channel with a threshold and edge.
* **Load / Save configuration**: keep one JSON file per experiment.

The configuration is locked while streaming.

### 2. Streaming

* Tick the probes and AUX panel to show; set the time window, display rate,
  channel spacing (or **Auto spacing**) and screen refresh rate.
* The band-pass and notch filters here affect **only the display**: the recorded
  data are never filtered by the program.

### 3. Force feedback

![Force feedback tab](docs/images/force_feedback.png)

1. **Offset**: with the subject relaxed, press **Measure offset (rest)**, or type it.
2. **MVC**: press **Record MVC** and ask for a maximal contraction. The maximum
   over 5 s (50 ms smoothing, offset removed) becomes the MVC. It can also be typed.
   From then on, the feedback is shown in **%MVC**.
3. **Trajectory**: set the target (%MVC), rest, ramp up, plateau, ramp down, rest
   and repetitions; the preview shows its shape. **Start trajectory** starts it,
   and also a recording of exactly the same duration if
   *Record during the trajectory* is ticked (both start on the same sample).
4. **Display**: by default the view *scrolls*: the current instant stays in the
   middle and the target moves from right to left (±5 s, adjustable), which
   gives precise control even in long trials. *Whole trial* shows the full
   trajectory on a fixed axis.
5. **Detach feedback panel** moves the feedback into its own window, opened on a
   second screen if there is one. **F11** toggles full screen. All other tabs
   keep working. Close the window to dock it back.

![Detached feedback window](docs/images/feedback_window.png)

### 4. Evoked potentials

![Evoked potentials tab](docs/images/evoked_potentials.png)

* Tick **Enable evoked potential detection**. The trigger is the one chosen in
  the Setup tab.
* Add channels: **Monopolar** (one channel) or **Virtual bipolar (A − B)**, two
  channels of the same grid subtracted.
* Each stimulus goes into the next of the **4 or 6 subplots**; when all are used,
  the oldest is overwritten. Every subplot overlays all channels, with their
  peak-to-peak values in the title (same colours). ▶ marks the newest.
* The bottom plot shows the **running average** of each channel.
* Settings: display window (default −5 … 50 ms), peak-to-peak window (yellow
  band), minimum interval between triggers, 50/60 Hz notch, band-pass
  (default 10–500 Hz, zero-phase), baseline removal, adaptive or fixed y-axis.
* **Reset averages** clears everything and restarts the stimulus count.

### Recording panel (always visible)

* Folder, file name and format (`.mat` / `.pkl`).
* *Stop automatically after N s* for fixed-duration recordings.
* If a file with the same name exists, `_001`, `_002`... is added: nothing is
  ever overwritten. After each recording a trailing number in the name is
  increased (`trial01` → `trial02`).
* **If the data stream stops** while recording, the data are saved at once as
  `<name>_interrupted.mat` and a warning explains what happened.

---

## Output file format

All signals share the same time base (the sampling frequency). Variables that
do not apply (for example no force channel) are saved as empty arrays `[]`.

| Variable | Content |
|---|---|
| `Data` | samples × channels, EMG in **mV**; probes concatenated in input order (IN1 → IN10) |
| `SamplingFrequency` | Hz |
| `gridname` | cell (grids × 1) with the electrode grid of each probe |
| `muscles` | cell (grids × 1) with the muscle labels |
| `ref_signal` | 1 × N force with offset removed and normalised to MVC (**%MVC**) |
| `Trigger` | N × 1 binary trigger (0/1) |
| `AUXchannels.Aux1 … Aux16` | N × 1, each recorded rear-panel channel in your unit; `aux_labels` describes them |
| `AUXchannels.force{1}` | `.path` (= ref_signal), `.path_target` (target trajectory, NaN outside it), `.path_fsamp`, `.raw` (force before offset/MVC), `.offset`, `.MVC`, `.units`, `.channel`, `.trajectory_parameters` |
| `AUXchannels.Trigger` | raw signal used to detect the trigger |
| `AUXchannels.Quaternions` | cell (1 × grids), each N × 4 `[W X Y Z]`, only if enabled |
| `AUXchannels.ProbeCounters` | cell (1 × grids), each N × 2, only if enabled |
| `AUXchannels.DeviceAccessory` | N × 4 device counters / status bits, only if enabled |
| `Info` | date, duration, software version, interruption flag and the full configuration (JSON text) |

Reading a file in Matlab:

```matlab
S = load('subject01_trial01.mat');
t = (0:size(S.Data,1)-1) / S.SamplingFrequency;
plot(t, S.Data(:, 1));                 % first EMG channel (mV)
force = S.AUXchannels.force{1};        % force struct
```

and in Python:

```python
from scipy.io import loadmat
S = loadmat("subject01_trial01.mat", squeeze_me=True, struct_as_record=False)
emg, fs = S["Data"], S["SamplingFrequency"]
```

`.pkl` files contain the same structure as a Python dictionary
(`pickle.load(open(path, "rb"))`).

Matlab v5 `.mat` files are limited to 2 GB per variable. Larger `Data` is saved
in single precision; for longer recordings use `.pkl`.

---

## Troubleshooting

### The program takes long to start

On some Windows computers the **first** start after a reboot or an antivirus
update can take from tens of seconds to a few minutes; the next starts take a
few seconds. The time is not spent by the program but by the **antivirus**
(e.g. Microsoft Defender), which scans every scientific-library file (numpy,
scipy, Qt) the first time it is loaded. As an example, on a university laptop
with Defender for Endpoint, loading the libraries of a freshly installed
environment took 182 s the first time and 1.9 s immediately afterwards. A
splash window shows that the program is loading.

To make every start fast, ask your IT department to exclude the program folder
(or the Python/Anaconda folder) from real-time scanning. Running it as `.exe`,
from the command prompt or from an IDE makes little difference: the same library
files are loaded in all cases.

### Cannot connect to the device

* Check that <http://169.254.1.10> opens the device web page. If not, check the
  cable, that the device is ON, and that the PC network adapter has a
  169.254.x.x address (or set it manually to e.g. `169.254.1.20`, mask `255.255.0.0`).
* Check that no other program (e.g. OTBioLab) is connected to the device.
* Allow the program in the Windows Firewall.

### A probe shows garbled signals / wrong number of channels

Stop and start streaming after connecting probes (the device configures
probes only when communication starts). See also
[Points to verify with new hardware](#points-to-verify-with-new-hardware).

### `This application failed to start because no Qt platform plugin could be initialized`

The PyQt5 installation is incomplete or mixed with another Qt. Reinstall it
inside the environment: `python -m pip install --force-reinstall PyQt5`.

### `install_windows.bat` says Python was not found

Install Python from python.org and tick **Add python.exe to PATH**. The
`python` command that opens the Microsoft Store is not a real Python.

---

## For developers

### Code structure

Every module starts with a docstring explaining what it does, **who calls it
and what it calls**. Following the data from the device to the file:

```
main.py                              entry point (splash screen, main window)
novecento_gui/
  config/device_constants.py         numbers from the device manual and protocol
  config/grid_definitions.py         electrode grids and channel maps
  config/acquisition_config.py       dataclasses edited by the Setup tab (+ JSON)
  device/crc8.py                     CRC8 of the commands
  device/novecento_protocol.py       configuration string, 2 ms packet layout, byte parsing
  device/novecento_device.py         TCP connection to the real device
  device/simulated_device.py         simulator producing the same byte stream
  device/acquisition_worker.py       thread: read -> parse -> convert -> emit; stall watchdog
  device/data_conversion.py          integers -> mV / V / quaternions
  core/acquisition_controller.py     glue: device, worker, processing, recording, GUI signals
  processing/                        ring buffer, decimation, filters, triggers, force, evoked potentials
  data/                              data chunks, recording buffer, .mat / .pkl writer
  gui/                               main window, the 4 tabs, recording panel, feedback window
tests/                               protocol, end-to-end and GUI tests
packaging/                           PyInstaller recipe for the Windows .exe
```

### Running the tests

From the repository folder, with the environment active:

```bash
python tests/test_protocol.py      # CRC, configuration string, packet sizes, simulator round trip
python tests/test_controller.py    # stream -> record .mat/.pkl -> reload, evoked p2p, stall auto-save
python tests/test_gui_smoke.py     # the whole GUI with the simulator; screenshots in tests/screenshots
```

### Building the Windows `.exe`

After option B of the installation:

```bat
packaging\build_exe.bat
```

The result is the folder `dist\NovecentoGUI` (with `NovecentoGUI.exe` inside).
Zip that folder as `NovecentoGUI-windows.zip` and attach it to a
[GitHub Release](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository).
It is a one-folder build on purpose: a one-file `.exe` unpacks all libraries to
a temporary folder at every start, which antivirus software rescans each time.

### Points to verify with new hardware

The protocol implementation follows OT Bioelettronica's documentation
(*Novecento+ configuration protocol v2.3*, *User manual v1.6*) and their public
Python example. A few details are not fully specified there:

* **Probe packet sizes**: computed as (channels + 6) × bytes × Fs/500, the formula
  of OT's example script. It matches the manual for 32/64/96-channel probes;
  the manual's tables for the 8-bipolar and 40-intramuscular probes give smaller
  sizes. If those probes show garbled data, check
  `novecento_protocol.compute_packet_layout`.
* **Channel order inside a probe packet**: assumed `[bio…, qW, qX, qY, qZ, acc1, acc2]`.
* **AUX conversion**: AUX1–4 use 5/2¹⁶/0.5 V per bit (as OT's example). The
  offset/sign of LOADCELL and EXT channels is not documented: check with a
  known voltage and adjust the scale in the Setup tab, or
  `device_constants.AUX_RAW_TO_VOLTS`.
* **Analog output source code** for IN8–IN10 follows the protocol table literally.

### Adding an electrode grid

Append a `GridDefinition(name, n_channels, channel_map, ied_mm, description)`
to `GRID_CATALOGUE` in `novecento_gui/config/grid_definitions.py`. It then
appears in the Setup tab for probes with that many channels.

---

## License

Copyright (C) 2026 Alejandro Pascual Valdunciel

This program is free software: you can redistribute it and/or modify it under
the terms of the **GNU General Public License v3.0** as published by the Free
Software Foundation. See [LICENSE](LICENSE).

It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR
PURPOSE.

Novecento+, OTBioLab and OT Bioelettronica are trademarks of their respective
owner.
