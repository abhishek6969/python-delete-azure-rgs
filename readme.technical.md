# Technical Documentation — `delete_rgs.py`

## Overview

`delete_rgs.py` is a single-file Python script that reads a CSV of Azure resource groups and deletes each one via the Azure CLI (`az group delete`). It uses only the Python standard library (`csv`, `subprocess`, `sys`, `datetime`).

## Entry Point

```python
if __name__ == "__main__":
```

The script expects exactly **two** positional command-line arguments:

| Argument | Description |
|---|---|
| `input_csv` | Path to the CSV file containing resource groups to delete. |
| `change_number` | A change/ticket reference (e.g. `CHG0033589`) used to name the output file. |

If the argument count is wrong, the script prints usage instructions and exits with code `1`.

## Core Function: `delete_resource_groups(input_csv, change_number)`

### 1. CSV Parsing

```python
with open(input_csv, newline="", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
```

- Opens the input file with `utf-8-sig` encoding to transparently strip the BOM (Byte Order Mark) that Excel often adds when saving CSV files.
- `csv.DictReader` maps each row to a dictionary keyed by the header names (`ResourceGroup`, `Subscription`).
- Both values are `.strip()`-ed to remove accidental whitespace.

### 2. Azure CLI Subprocess Call

For each row, the script spawns an `az group delete` command:

```python
result = subprocess.run(
    ["az", "group", "delete",
     "--name", rg_name,
     "--subscription", subscription,
     "--yes", "--no-wait"],
    capture_output=True, text=True, timeout=120,
    shell=True
)
```

#### Key flags explained

| Flag / Parameter | Purpose |
|---|---|
| `--yes` | Suppresses the interactive confirmation prompt so the script can run unattended. |
| `--no-wait` | Tells Azure to accept the delete request and return immediately without waiting for the resource group to be fully removed. The CLI exits as soon as ARM returns HTTP 202 Accepted. |
| `capture_output=True` | Captures both `stdout` and `stderr` into the `result` object instead of printing to the console. |
| `text=True` | Decodes captured output as UTF-8 strings (instead of raw bytes). |
| `timeout=120` | Kills the subprocess if Azure CLI does not respond within 120 seconds. This guards against network hangs or CLI freezes. |
| `shell=True` | **Required on Windows.** The Azure CLI is installed as `az.cmd` (a batch file), which cannot be invoked directly by `subprocess` without a shell wrapper. On Linux/macOS this flag is not strictly necessary but is harmless. |

#### Return-code interpretation

| `returncode` | Meaning |
|---|---|
| `0` | Azure ARM accepted the delete request. The deletion is now running **asynchronously** in the background. This does **not** mean the RG is already gone. |
| Non-zero | The request was **rejected** outright — e.g. resource group not found, insufficient permissions, deny assignment, or resource lock. The error details are in `result.stderr`. |

### 3. Error Handling

```python
except Exception as e:
    status = "Error"
    error = str(e)
```

The `try/except` wraps only the `subprocess.run` call. It catches:

- **`subprocess.TimeoutExpired`** — the 120-second timeout was exceeded.
- **`FileNotFoundError`** — `az` CLI is not installed or not on `PATH`.
- **`OSError`** — other OS-level failures.

Critically, the exception is **logged but does not break the loop**. The script continues to process the remaining resource groups.

### 4. Result Collection

Each resource group's outcome is appended to a `results` list as a dictionary:

```python
results.append({
    "ResourceGroup": rg_name,
    "Subscription": subscription,
    "Status": status,       # "Success" | "Failed" | "Error"
    "Error": error,         # empty string on success
    "Timestamp": datetime.now().isoformat()
})
```

### 5. Output CSV

```python
output_csv = f"{change_number}_deletion_results.csv"
with open(output_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=[...])
    writer.writeheader()
    writer.writerows(results)
```

- The output filename is derived from the `change_number` argument (e.g. `CHG0033589_deletion_results.csv`), tying the results to the change ticket for audit purposes.
- `newline=""` prevents `csv.writer` from inserting extra blank lines on Windows.
- `encoding="utf-8"` ensures error messages containing unicode characters are written correctly.

## Data Flow Diagram

```
┌──────────┐    read     ┌──────────────────────┐
│ rgs.csv  │───────────> │  csv.DictReader      │
└──────────┘             │  (row by row)        │
                         └──────────┬───────────┘
                                    │ for each row
                                    ▼
                         ┌──────────────────────┐
                         │  subprocess.run(      │
                         │    az group delete    │
                         │    --no-wait --yes)   │
                         └──────────┬───────────┘
                                    │ returncode + stderr
                                    ▼
                         ┌──────────────────────┐
                         │  results[] list       │
                         │  (status, error, ts)  │
                         └──────────┬───────────┘
                                    │ after all rows
                                    ▼
                         ┌──────────────────────────────┐
                         │  CHGxxxxx_deletion_results.csv│
                         └──────────────────────────────┘
```

## Status Values Reference

| Status | Meaning | Action Required |
|---|---|---|
| `Success` | Delete request accepted by ARM (HTTP 202). Deletion is running asynchronously. | Verify later with `az group show`. |
| `Failed` | ARM rejected the request. See `Error` column for details (deny assignment, lock, not found, permission denied). | Investigate the error; may need to remove locks/deny assignments or escalate permissions. |
| `Error` | Python-level exception (timeout, CLI not found, OS error). | Check CLI installation, network connectivity, or increase timeout. |

## Known Failure Scenarios

1. **Deny Assignments** — Azure Container Apps and other managed services create deny assignments on their managed resource groups. These block deletion even if the caller has Contributor/Owner role. Resolution: delete the parent Container App Environment first, which removes the deny assignment.

2. **Resource Locks** — `CanNotDelete` or `ReadOnly` locks prevent deletion. Remove the lock via `az lock delete` before retrying.

3. **Insufficient Permissions** — The logged-in identity needs at minimum `Microsoft.Resources/subscriptions/resourcegroups/delete` permission on each target resource group.

4. **Subscription Not Found** — A typo in the subscription name column, or the identity does not have access to the subscription.
