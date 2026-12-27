# Test a generated part with one macro run

[Macro for CATIA](../examples/accept/K5_accept.CATScript) · [Macro for cscript](../examples/accept/K5_accept.vbs) · [Digests](../examples/accept/SHA256SUMS) · [How a report is judged](../formats/h106.md) · [Report a result](https://github.com/MLYengineering/catre/issues/1)

**The macro has run on one installation.** CATIA V5R21 SP0 completed every step on K5.13. See the [first native run](NATIVE-RUN-1.md). Another installation or release is a new result. A stop at the first step is a useful result.

The macro performs the [circle test](CATIA-TESTING.md#circle-test) for you. It opens one of our generated parts, reads the tree, checks that the pocket radius is a driving dimension, changes it from 15 to 18 mm, updates, saves a copy, reopens the copy and measures after each step. It writes a text report line by line. If CATIA crashes, the report still shows the step.

Unlike the [twin macro](TWIN.md), this one opens a file that CATIA did not write. One installation with R21 SP0 has opened it without a prompt. Another may refuse it, show a repair prompt or crash.

## Before you run it

You decide where you are allowed to run this. See the [conditions](CATIA-TESTING.md#before-opening-a-file). Read the macro first. It is plain text of 432 lines.

* Start CATIA V5 with **no document open**, outside a PLM session, with nothing unsaved anywhere.
* Create a **new empty folder with a neutral name**, for example `C:\catre-test`. CATIA stores the save path inside a part.
* Put **one** generated part into it: [K5_13.CATPart](https://github.com/MLYengineering/catre/raw/main/examples/native/K5_13.CATPart) first. No Python is needed. Verify its [digest](../examples/native/K5_13.sha256), for example with `Get-FileHash .\K5_13.CATPart -Algorithm SHA256` in PowerShell. Use a fresh copy and a fresh folder for every run.
* The macro opens only a file with the byte size of K5.7, K5.9, K5.11, K5.12 or K5.13, and the copy it saved itself. It adds no constraint and builds nothing. It changes no setting, deletes nothing and overwrites nothing.
* Do not use it on K8, on derivatives or on a damaged control.

## Run it inside CATIA

1. Download [K5_accept.CATScript](https://github.com/MLYengineering/catre/raw/main/examples/accept/K5_accept.CATScript). Compare its SHA-256 with the [published digest](../examples/accept/SHA256SUMS).
2. In CATIA choose **Tools → Macro → Macros**, add the folder that holds the script as a macro library of type Directories, select `K5_accept.CATScript` and choose **Run**.
3. Enter the full path of the part, for example `C:\catre-test\K5_13.CATPart`.
4. Watch the run. If a warning, a repair prompt or any other dialog appears, note its text, answer **No** or **Cancel** and stop.

From a command prompt, with the same empty CATIA session open:

```bat
cscript //nologo K5_accept.vbs C:\catre-test\K5_13.CATPart
```

## What happens

| Step | What the macro does | What it writes |
|---|---|---|
| open | Opens the part | `open=done`, or the report ends at `mark.open` |
| tree | Looks for `Pad_Block` and `Pocket_Circle` | Counts and both flags |
| stored solid | Measures before any update | Volume and centroid as the file stored them |
| first update | Updates the part and measures | The same readings again |
| driving radius | Reads the constraint of the circle. **Stops** unless it is one driving radius of 15 mm | Type, mode, status |
| edit | Sets the radius to 18 mm and measures before the update | Update flags of sketch and pocket |
| edit update | Updates and measures | Volume 169,021.24 mm³ is expected |
| save | Saves `accept_edited.CATPart` | |
| reopen | Closes, opens the copy, measures, updates, measures | Whether the edit survived |
| resave | Saves `accept_reopened.CATPart`, so that closing asks nothing | `result=complete` |

Each snapshot holds 13 readings and the volume with its centroid. A reading that fails is written as `unreadable` and does not stop the run.

## The fresh session

Close CATIA, start it again with no document open and **run the macro a second time with the same path**. It finds the complete first run, opens `accept_edited.CATPart` in the fresh session, measures, updates, measures and saves `accept_fresh.CATPart`. It writes `accept_restart.txt`. The macro cannot know that CATIA was restarted. Please say so in your message.

## If it stops or CATIA crashes

The macro stops at the first failure and says where. Close any open part **without saving** and do not run it again on that folder. The report ends with `result=stopped`, a stage, a reason code and the error number and text that CATIA gave. After a crash the last line names the step that was running. Do not trigger the crash a second time. Send the report as it is.

## What to send back

**The text of `accept_report.txt` is enough**, and `accept_restart.txt` if you ran the second pass. Paste them into the [shared test thread](https://github.com/MLYengineering/catre/issues/1) and add the part you used, your release, service pack and whether Update is set to automatic or manual. The reports hold numbers, flags and the error text of CATIA. They name no path, user or machine. Read the error text before you send it.

The saved copies are the first files that CATIA wrote from one of ours. They would let us compare bytes. Sharing them is your choice. They contain the folder path, and they may contain details of your installation that we have not mapped. A student edition marks its files.

Then test the next part in a new session and a new folder: [K5_12.CATPart](https://github.com/MLYengineering/catre/raw/main/examples/native/K5_12.CATPart), [K5_11.CATPart](https://github.com/MLYengineering/catre/raw/main/examples/native/K5_11.CATPart) and [K5_9.CATPart](https://github.com/MLYengineering/catre/raw/main/examples/native/K5_9.CATPart) as controls. The parts differ in few streams, so different outcomes point to those streams.

## For maintainers

Check the [driving radius](RETURNED.md#check-the-driving-radius) after Update and on both reopens. Record any missing evidence alongside the first failing step, even when the measured diameter is correct.

```sh
python -m tools.accept106 check path/to/returned/folder
python -m unittest tools.test_accept106
```

The first command names the candidate by its digest, walks the steps in order and reports the first one with a finding. From volume and centroid it derives diameter, depth and roof. It counts a run as native only if the saved copies are CATIA containers. A run against the stand-in saves text files and never counts.
