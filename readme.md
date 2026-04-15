# Delete Azure Resource Groups — Subscription Decommissioning

## Purpose

When an Azure subscription is being decommissioned, all resource groups within it must be deleted as part of the cleanup process. Doing this manually through the Azure Portal is slow, error-prone, and impractical when dozens of resource groups span multiple subscriptions.

This script **automates the bulk deletion of Azure Resource Groups** listed in a CSV file, providing a fast, auditable, and repeatable way to clear subscriptions during decommissioning.

## How It Works

1. **Prepare a CSV file** listing every resource group and its parent subscription.
2. **Run the script** with the CSV and a change-management ticket number.
3. The script issues a delete request for each resource group via the Azure CLI.
4. A **results CSV** is generated (named after the change number) recording the outcome of every deletion — success, failure, or error — along with timestamps.

## Prerequisites

| Requirement | Details |
|---|---|
| **Python 3.x** | Standard library only — no extra packages needed. |
| **Azure CLI** | Must be installed and available on `PATH`. |
| **Azure Login** | Run `az login` before executing the script. The logged-in identity must have the *Contributor* (or equivalent delete) role on the target subscriptions. |

## Usage

```
python delete_rgs.py <input_csv> <change_number>
```

**Example:**

```
python delete_rgs.py rgs.csv CHG0033589
```

## Input CSV Format

A simple two-column CSV with a header row:

```csv
ResourceGroup,Subscription
my-resource-group,My-Subscription-Name
another-rg,Another-Subscription
```

## Output

The script produces a results file named `<change_number>_deletion_results.csv` containing:

| Column | Description |
|---|---|
| ResourceGroup | Name of the resource group |
| Subscription | Subscription the RG belongs to |
| Status | `Success`, `Failed`, or `Error` |
| Error | Error message (empty on success) |
| Timestamp | ISO 8601 timestamp of the operation |

## Important Notes

- Deletions are **asynchronous** (`--no-wait`). A `Success` status means Azure **accepted** the delete request — the actual removal happens in the background and may take several minutes.
- To confirm a resource group has been fully deleted, run:
  ```
  az group show --name <rg-name> --subscription <sub-name>
  ```
  A `ResourceGroupNotFound` error confirms deletion is complete.
- If a resource group has **deny assignments** or **resource locks**, the deletion will be rejected and logged as `Failed`.
- The script **does not stop** on individual failures — it processes every row in the CSV and logs all results.
