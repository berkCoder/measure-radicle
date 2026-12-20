# Radicle Length Measurement

Measure the length of seedling roots (radicles) in petri dish photos. Click where each root starts and ends, and the program traces the root along its real, curved path and converts the length to millimetres.

## Features

- **Follows curved roots.** Lengths are measured along the root itself, not as a straight line from base to tip.
- **Copes with crowded dishes.** Roots that run close together or touch are traced separately, and you can add extra clicks to steer the trace.
- **Calibrates without a ruler.** You can use the petri dish rim as the scale. A ruler, or a scale you already know, also works.
- **Live preview.** The traced path and its length in millimetres update as you click, so you can check them before accepting.
- **Measures many roots at once.** Measure several roots per photo and several photos per run. Every result is added to one CSV file.
- **Saves annotated images.** Each photo gets a copy with the traced roots and their lengths drawn on it.
- **Handles light or dark roots.** White roots on dark paper and dark roots on light agar are both detected automatically.

## Contents

- [Installation](#installation)
- [Quick start](#quick-start)
- [Step-by-step guide](#step-by-step-guide)
- [Controls](#controls)
- [Command-line options](#command-line-options)
- [Output](#output)
- [Taking good photos](#taking-good-photos)
- [How it works](#how-it-works)
- [Accuracy](#accuracy)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## Installation

You need **Python 3.10 or newer**.

1. Download the project:

   ```bash
   git clone https://github.com/berkCoder/measure-radicle.git
   cd measure-radicle
   ```

2. Create a virtual environment and install the dependencies:

   **macOS / Linux**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   **Windows (PowerShell)**

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Check that it works:

   ```bash
   python measure_radicle/main.py --help
   ```

## Quick start

Measure the roots in `photo.jpg`, which shows a 90 mm petri dish:

```bash
python measure_radicle/main.py photo.jpg --dish-mm 90
```

A window opens and walks you through three steps. Each window shows its own instructions at the top.

1. **Calibrate:** click 5–8 points around the dish rim.
2. **Select:** drag a box around each root you want to measure, then press Enter.
3. **Trace:** for each root, click its base and then its tip, check the red line, and press Enter.

The lengths are printed in the terminal, added to `radicle_lengths.csv`, and drawn on `photo_measured.png`.

## Step-by-step guide

### Step 1: Calibrate

The program has to know how many pixels make up one millimetre. There are three ways to tell it.

| Method      | Command                   | Best when                                         |
| ----------- | ------------------------- | ------------------------------------------------- |
| Dish rim    | `--dish-mm 90`            | There is no ruler in the photo.                   |
| Ruler       | `--scale-mm 10` (default) | A ruler is in the photo.                          |
| Known scale | `--px-per-mm 8.978`       | Every photo was taken with the same camera setup. |

**Dish rim.** Click 5–8 points spread evenly around the rim of the dish. A yellow circle is fitted through your clicks, and it should sit on the rim. If your points are bunched together or one of them misses the rim, the window explains the problem in red and asks you to click again.

> **Use your dish's real diameter.** Measure your own dish with a ruler. A dish sold as "90 mm" can be 86–88 mm across on the inside. Use the measurement of the edge you click on.

**Ruler.** First drag a box around the ruler to zoom in, then click two marks a known distance apart. Points that are further apart give a more accurate scale, so `--scale-mm 50` beats the default of 10 mm.

**Known scale.** After every calibration the program prints a line like `Scale: 8.978 px/mm (reuse with --px-per-mm 8.978)`. If the camera, zoom and distance stay the same for every photo, pass that value and skip calibration from then on.

### Step 2: Select the radicles

Drag a box around each root you want to measure. The boxes are numbered in the order you draw them, and these numbers are used in the results. Boxes may overlap. Press **Enter** when you are done.

Each box opens zoomed in during the next step, so a box that fits closely around its root makes clicking easier.

### Step 3: Trace each radicle

For each box, click:

1. the **base**, where the radicle leaves the seed;
2. the **tip**, where the root ends.

The red line shows the path the program traced along the root, and the length in millimetres appears at the top of the window.

If the line jumps to a neighbouring root or cuts a corner, click a point on the correct root between the base and tip. Points are joined in the order you click them, and you can add up to 10 points in between. Press **u** to undo a click, then press **Enter** to accept.

### Results

When every root is done, a summary window shows each length and where it was saved. Press any key to continue to the next photo, or to exit.

## Controls

| Key / action       | Effect                                            |
| ------------------ | ------------------------------------------------- |
| Left click         | Place a point                                     |
| Drag               | Draw a box (Step 2 and the ruler box)             |
| `Enter` or `Space` | Accept and continue                               |
| `u`                | Undo the last point or box                        |
| `r`                | Clear all points or boxes in this window          |
| `Esc`              | Quit the program. Results already saved are kept. |

## Command-line options

```text
python measure_radicle/main.py [IMAGES ...] [options]
```

| Option          | Default               | Description                                                              |
| --------------- | --------------------- | ------------------------------------------------------------------------ |
| `IMAGES`        | `radicle.jpg`         | One or more `.jpg`, `.jpeg` or `.png` files, or folders containing them. |
| `--dish-mm MM`  | –                     | Calibrate from the dish rim; MM is the dish diameter.                    |
| `--scale-mm MM` | `10`                  | The distance between the two ruler marks you click.                      |
| `--px-per-mm N` | –                     | Skip calibration and use this scale.                                     |
| `--polarity`    | `auto`                | `light` for roots lighter than the background, `dark` for darker ones.   |
| `--csv FILE`    | `radicle_lengths.csv` | The CSV file results are added to.                                       |
| `--debug`       | off                   | After each root, show the root-strength map used for tracing.            |

Examples:

```bash
python measure_radicle/main.py photos/ --dish-mm 88
python measure_radicle/main.py day1.jpg day2.jpg --px-per-mm 8.978 --csv experiment_a.csv
python measure_radicle/main.py dark_roots.png --polarity dark --debug
```

When you pass a folder, every `.jpg`, `.jpeg` and `.png` in it is measured in alphabetical order. Images ending in `_measured` are skipped. If a file isn't found where you run the command, the program also looks in the `measure_radicle` folder.

## Output

### CSV file

Each measured root adds one row. Results from earlier runs are kept, so one file can collect a whole experiment.

| Column      | Meaning                                                                     |
| ----------- | --------------------------------------------------------------------------- |
| `image`     | File name of the photo                                                      |
| `radicle`   | Box number from Step 2                                                      |
| `length_mm` | Length in millimetres                                                       |
| `length_px` | Length in pixels, before conversion                                         |
| `px_per_mm` | Scale used for this photo                                                   |
| `method`    | Whether the root was traced as light or dark, and how many clicks were used |

```csv
image,radicle,length_mm,length_px,px_per_mm,method
radicle.jpg,1,26.626,239.1,8.9784,"light trace, 2 clicks"
radicle.jpg,2,42.301,379.8,8.9784,"light trace, 2 clicks"
```

The file opens directly in Excel, Google Sheets, R or pandas.

### Annotated image

`<photo>_measured.png` is saved next to each photo. It shows every traced path in red, each base as a yellow dot, each root's number at its tip, and a list of all lengths in the top-left corner. Keep these images with your data so you can check any measurement later.

## Taking good photos

Good quality matters a lot.

- **Shoot straight down,** with the camera parallel to the dish.
- **Take the lid off.** Glare and condensation on the lid hide thin roots.
- **Use even, diffuse light.** Avoid harsh shadows and reflections.
- **Pick a background that contrasts with the roots.** White roots show up best on dark filter paper and dark roots show up best on a light background.
- **Fill the frame with the dish,** and use the highest resolution possible.
- **Keep the setup fixed** between photos, so you can reuse one --px-per-mm value for the whole experiment.

## How it works

1. **Root enhancement.** Within each box, the image is converted to a "root likeness" map. White roots stand out by their low colour saturation, and dark roots by their low brightness. A multi-scale ridge filter (Sato) then strengthens thin line-shaped structures and suppresses paper texture.
2. **Path finding.** Each click is moved onto the nearest strong ridge pixel. A minimum-cost path, like a GPS route that prefers roads, is then found between consecutive clicks, so the path stays on the root instead of crossing the background.
3. **Polarity.** With `--polarity auto`, the path is traced both as a light root and as a dark root, and the version that follows the stronger ridge is kept.
4. **Length.** The pixel path is smoothed to remove the zig-zag of pixel steps, which would otherwise overestimate the length. The length of the smoothed curve is then divided by the pixels-per-millimetre scale.
5. **Calibration.** For the dish rim, a circle is fitted to your clicks by least squares, and the scale is its diameter in pixels divided by the diameter you entered.

Very large photos are processed at a reduced working size, so tracing stays fast. Lengths are always reported in the original image's pixels.

## Troubleshooting

| Problem                                        | Fix                                                                                                                                                                                               |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Could not find radicle.jpg`                   | Give the path to your photo: `python measure_radicle/main.py path/to/photo.jpg`.                                                                                                                  |
| The red line jumps to another root             | Click a point on the correct root between the base and tip.                                                                                                                                       |
| The red line ignores a faint root              | Try `--polarity light` or `--polarity dark`, and use `--debug` to see whether the root shows up in the strength map. If it doesn't, retake the photo with better contrast or a higher resolution. |
| "crosses an area with no visible root" warning | Part of the trace runs through background. Check the red line and add a point where it leaves the root.                                                                                           |
| The dish circle is rejected                    | Spread the points around the whole rim instead of one side, and click exactly on the rim edge.                                                                                                    |
| "rim is slightly out of round" warning         | The camera wasn't straight above the dish. Lengths may be off by about 1 %; retake the photo if that matters.                                                                                     |
| Windows are too big or small for the screen    | Change `MAX_W` and `MAX_H` near the top of `main.py`.                                                                                                                                             |
| `ImportError: libGL.so.1` (Linux)              | Install the OpenGL library OpenCV needs: `sudo apt install libgl1`.                                                                                                                               |
| No window appears                              | The program needs a desktop session. It won't open windows over plain SSH or inside a headless server.                                                                                            |

## Contributing

Bug reports, ideas and pull requests are welcome.

1. Fork the repository and create a branch: `git checkout -b my-feature`.
2. Make your change, and check it on at least one real dish photo.
3. Open a pull request that describes what changed and why. Include a before/after screenshot if the change affects the output.

When reporting a problem, include the command you ran, the terminal output, and if possible the photo or a crop of it.

## License

Released under the [MIT License](LICENSE).
