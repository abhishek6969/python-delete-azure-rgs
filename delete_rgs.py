# ============================================================================
# Delete Azure Resource Groups from a CSV list using Azure CLI.
#
# Prerequisites:
#   - Azure CLI must be installed (https://learn.microsoft.com/en-us/cli/azure/install-azure-cli)
#   - You MUST be logged in to Azure CLI before running this script.
#     Run:  az login
#     Or for service principal:  az login --service-principal -u <app-id> -p <secret> --tenant <tenant-id>
#     Verify with:  az account show
#
# Input CSV format:
#   ResourceGroup,Subscription
#   my-rg-01,My-Sub-Name
#
# Usage:
#   python delete_rgs.py <input_csv> <change_number>
# ============================================================================

import csv
import subprocess
import sys
from datetime import datetime


def delete_resource_groups(input_csv: str, change_number: str):
    results = []

    with open(input_csv, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rg_name = row["ResourceGroup"].strip()
            subscription = row["Subscription"].strip()
            print(f"Deleting RG '{rg_name}' in subscription '{subscription}'...")

            try:
                # --yes      : skip the "Are you sure?" confirmation prompt
                # --no-wait  : tells Azure to accept the delete request and return immediately
                #              without waiting for the RG to be fully deleted.
                #
                # How --no-wait affects subprocess results:
                #   Azure CLI sends the delete request to ARM (Azure Resource Manager).
                #   ARM validates the request (checks RG exists, permissions, locks, etc.)
                #   and returns an HTTP 202 Accepted if the request is valid.
                #   At that point the CLI exits with returncode 0 — the subprocess finishes.
                #
                #   So returncode 0 means "delete was accepted & started" — NOT "delete is done".
                #   A non-zero returncode means the request itself was rejected (e.g. RG not found,
                #   permission denied, resource lock, bad subscription name). That error text
                #   is captured in result.stderr.
                #
                #   The actual deletion continues asynchronously in Azure. To confirm completion
                #   later, run:  az group show --name <rg> --subscription <sub>
                #   A "ResourceGroupNotFound" error means it was successfully deleted.
                result = subprocess.run(
                    [
                        "az", "group", "delete",
                        "--name", rg_name,
                        "--subscription", subscription,
                        "--yes", "--no-wait"
                    ],
                    capture_output=True, text=True, timeout=120,
                    shell=True  # Required on Windows: az is az.cmd (batch file)
                )
                if result.returncode == 0:
                    status = "Success"  # Delete accepted by Azure, running in background
                    error = ""
                    print(f"  -> Delete initiated for '{rg_name}'")
                else:
                    status = "Failed"  # Azure rejected the request outright
                    error = result.stderr.strip()
                    print(f"  -> Failed: {error}")
            except Exception as e:
                # Catches subprocess timeout, OS errors, etc.
                # Logged but does NOT break the loop — next RG is still processed.
                status = "Error"
                error = str(e)
                print(f"  -> Error: {error}")

            results.append({
                "ResourceGroup": rg_name,
                "Subscription": subscription,
                "Status": status,
                "Error": error,
                "Timestamp": datetime.now().isoformat()
            })

    # Write results CSV named after the change number for audit/archive
    output_csv = f"{change_number}_deletion_results.csv"
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["ResourceGroup", "Subscription", "Status", "Error", "Timestamp"])
        writer.writeheader()
        writer.writerows(results)

    print(f"\nResults written to {output_csv}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python delete_rgs.py <input_csv> <change_number>")
        print("Example: python delete_rgs.py rgs_to_delete.csv CHG0012345")
        sys.exit(1)

    delete_resource_groups(sys.argv[1], sys.argv[2])
