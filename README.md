# Kubernetes Upgrade Assessment Tool

This repository provides a lightweight CLI tool to gather Kubernetes cluster data for upgrade readiness assessments.

## What it does

`kube_upgrade_assessment.py` collects cluster inventory and configuration data needed for a manual or semi-automated upgrade review.

It gathers:

- Kubernetes version and cluster info
- Node status and runtime details
- Namespaces and API resources
- Installed API services
- Workloads: deployments, statefulsets, daemonsets, jobs, cronjobs
- CRD inventory and YAML definitions
- Admission webhook configurations
- Resource pressure data (`kubectl top`)

## Requirements

- Python 3.8+
- `kubectl` installed and configured for the target cluster

## Usage

From the repository folder:

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0
```

Optional output format:

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0 --format json --output report
```

Skip metrics-server top commands if unavailable:

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0 --skip-top
```

## Mode and Approval

The default run mode is `assessment`.

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0
```

To run in upgrade mode, you must explicitly approve it:

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0 --upgrade --approve-upgrade
```

If `--approve-upgrade` is omitted, the script will fail fast with a safety error.

For a dry-run simulation without applying changes:

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0 --upgrade --approve-upgrade --dry-run
```

This produces the same assessment report but makes it explicit that no changes will be applied.

## AI Model Assessment

Use AI to generate a concise upgrade recommendation summary when you have `OPENAI_API_KEY` configured.

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0 --ai
```

To override the model:

```powershell
python kube_upgrade_assessment.py --source-version 1.22.0 --target-version 1.26.0 --ai --ai-model gpt-4o-mini
```

## Output

- `upgrade_assessment.md` by default
- or `upgrade_assessment.json` if `--format json` is used

The generated markdown report includes raw command outputs and a review checklist aligned with the upgrade assessment prompt.

## Notes

This tool is designed to collect evidence; it does not replace a full compatibility analysis. Use the report as input for verifying API removals, CRD compatibility, controllers, networking, storage, and security risks before performing a Kubernetes upgrade.
