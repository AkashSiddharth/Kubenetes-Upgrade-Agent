#!/usr/bin/env python3
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from datetime import datetime

ENV_FILE = ".env"
DEFAULT_MODEL = "gpt-3.5-turbo"


def load_env_file(path=ENV_FILE):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value

COMMANDS = [
    ("kubectl_version", ["kubectl", "version", "--output=json"]),
    ("cluster_info", ["kubectl", "cluster-info"]),
    ("nodes_wide", ["kubectl", "get", "nodes", "-o", "wide"]),
    ("namespaces", ["kubectl", "get", "ns"]),
    ("api_resources", ["kubectl", "api-resources"]),
    ("api_services", ["kubectl", "get", "apiservices"]),
    ("all_resources", ["kubectl", "get", "all", "-A"]),
    ("deployments", ["kubectl", "get", "deploy", "-A"]),
    ("statefulsets", ["kubectl", "get", "sts", "-A"]),
    ("daemonsets", ["kubectl", "get", "ds", "-A"]),
    ("jobs", ["kubectl", "get", "jobs", "-A"]),
    ("cronjobs", ["kubectl", "get", "cronjobs", "-A"]),
    ("crds", ["kubectl", "get", "crd"]),
    ("crds_yaml", ["kubectl", "get", "crd", "-o", "yaml"]),
    ("validating_webhooks", ["kubectl", "get", "validatingwebhookconfigurations"]),
    ("mutating_webhooks", ["kubectl", "get", "mutatingwebhookconfigurations"]),
    ("top_nodes", ["kubectl", "top", "nodes"]),
    ("top_pods", ["kubectl", "top", "pods", "-A"]),
]

MARKDOWN_TEMPLATE = """# Kubernetes Upgrade Assessment Report

## Overview

- Source Version: {source_version}
- Target Version: {target_version}
- Generated: {timestamp}
- Cluster Context: `{context}`

## Command Results

{sections}

## Analysis Checklist

1. Gather cluster information
2. Inventory resources
3. Discover CRDs
4. Identify controllers and operators
5. Analyze release notes
6. API removal analysis
7. Deprecated API analysis
8. CRD compatibility analysis
9. Controller and operator compatibility
10. Admission webhook analysis
11. Networking compatibility analysis
12. Storage compatibility analysis
13. Security compatibility analysis
14. Runtime compatibility analysis
15. Resource pressure analysis
16. Upgrade simulation
17. Failure scenario analysis

> Note: This report gathers raw cluster data. Review the sections above to complete the upgrade readiness assessment.
"""


class CommandError(Exception):
    pass


def run_command(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise CommandError(f"Command not found: {command[0]}") from exc

    return {
        "command": " ".join(shlex.quote(part) for part in command),
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def gather_commands(skip_top):
    results = {}
    for name, command in COMMANDS:
        if skip_top and name in ("top_nodes", "top_pods"):
            continue
        try:
            results[name] = run_command(command)
        except CommandError as exc:
            results[name] = {
                "command": " ".join(shlex.quote(part) for part in command),
                "returncode": 127,
                "stdout": "",
                "stderr": str(exc),
            }
        except Exception as exc:
            results[name] = {
                "command": " ".join(shlex.quote(part) for part in command),
                "returncode": -1,
                "stdout": "",
                "stderr": str(exc),
            }
    return results


def render_markdown(report, output_path):
    sections = []
    for name, payload in report["commands"].items():
        sections.append(f"### {name.replace('_', ' ').title()}\n\n```
        {payload['stdout'] or payload['stderr']}```")

    if report.get("ai_assessment"):
        sections.append("## AI Model Assessment\n\n" + report["ai_assessment"])

    content = MARKDOWN_TEMPLATE.format(
        source_version=report["source_version"],
        target_version=report["target_version"],
        timestamp=report["timestamp"],
        context=report["context"],
        sections="\n\n".join(sections),
    )
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)
    return output_path


def write_json(report, output_path):
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return output_path


AI_PROMPT_TEMPLATE = """You are a Kubernetes platform engineer. Review the following Kubernetes cluster assessment data and produce a detailed readiness report.

Mode: {mode}
Dry-run: {dry_run}
Source Version: {source_version}
Target Version: {target_version}

Provide:
- Upgrade recommendation: APPROVED / CONDITIONAL / NOT RECOMMENDED
- Critical issues
- High risks
- Warnings
- Required actions before upgrade
- Post-upgrade validations
- Readiness score (0-100)
- Confidence score (0-100%)

Use evidence from the inputs only. Do not invent cluster details.

Cluster data:
{cluster_data}
"""


def ensure_kubectl_available():
    if shutil.which("kubectl") is None:
        raise CommandError("kubectl executable not found in PATH. Install kubectl and configure cluster access.")


def parse_args():
    parser = argparse.ArgumentParser(description="Collect Kubernetes cluster data for upgrade readiness assessment.")
    parser.add_argument("--source-version", required=True, help="Current Kubernetes source version")
    parser.add_argument("--target-version", required=True, help="Desired Kubernetes target version")
    parser.add_argument("--output", default="upgrade_assessment", help="Output base filename (without extension)")
    parser.add_argument("--format", choices=["json", "md"], default="md", help="Report output format")
    parser.add_argument("--skip-top", action="store_true", help="Skip kubectl top commands if metrics-server is unavailable")
    parser.add_argument("--upgrade", action="store_true", help="Run in upgrade mode; requires --approve-upgrade")
    parser.add_argument("--approve-upgrade", action="store_true", help="Explicitly approve upgrade mode execution")
    parser.add_argument("--dry-run", action="store_true", help="Run upgrade simulation without applying any changes")
    parser.add_argument("--model", help="Override AI model name")
    return parser.parse_args()


def collect_ai_input(report):
    keys = [
        "kubectl_version",
        "cluster_info",
        "nodes_wide",
        "api_resources",
        "api_services",
        "crds",
        "validating_webhooks",
        "mutating_webhooks",
    ]
    sections = []
    for key in keys:
        payload = report["commands"].get(key, {})
        output = payload.get("stdout") or payload.get("stderr") or ""
        sections.append(f"### {key}\n{output}")
    return "\n\n".join(sections)


def generate_ai_assessment(report, model_name, api_key):
    try:
        import openai
    except ImportError:
        return "AI assessment skipped: openai package not installed. Install it with requirements.txt."

    if not api_key:
        return "AI assessment skipped: MODEL_API_KEY or OPENAI_API_KEY not set."

    openai.api_key = api_key
    cluster_data = collect_ai_input(report)
    prompt = AI_PROMPT_TEMPLATE.format(
        cluster_data=cluster_data,
        mode=report.get("mode", "assessment"),
        source_version=report.get("source_version", "unknown"),
        target_version=report.get("target_version", "unknown"),
    )

    try:
        response = openai.ChatCompletion.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "You are a helpful assistant that summarizes Kubernetes upgrade readiness."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=900,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        return f"AI assessment failed: {exc}"


def main() -> int:
    args = parse_args()
    try:
        ensure_kubectl_available()
    except CommandError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    load_env_file()

    if args.upgrade and not args.approve_upgrade:
        print("ERROR: Upgrade mode requires explicit approval with --approve-upgrade.", file=sys.stderr)
        return 1

    mode = "upgrade" if args.upgrade else "assessment"
    report = {
        "source_version": args.source_version,
        "target_version": args.target_version,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "context": os.getenv("KUBECONFIG", "default"),
        "mode": mode,
        "dry_run": args.dry_run,
        "commands": gather_commands(args.skip_top),
    }

    model_api_key = os.getenv("MODEL_API_KEY") or os.getenv("OPENAI_API_KEY")
    model_name = args.model or os.getenv("MODEL_VERSION") or os.getenv("OPENAI_MODEL") or DEFAULT_MODEL

    if model_api_key:
        report["ai_assessment"] = generate_ai_assessment(report, model_name, model_api_key)
    else:
        report["ai_assessment"] = "AI assessment skipped: MODEL_API_KEY or OPENAI_API_KEY not configured."

    if args.format == "json":
        output_file = f"{args.output}.json"
        write_json(report, output_file)
    else:
        output_file = f"{args.output}.md"
        render_markdown(report, output_file)

    if args.upgrade:
        print("Upgrade mode was requested.")
        if args.dry_run:
            print("Dry-run enabled: no changes are applied.")
        else:
            print("Note: this tool currently generates an upgrade assessment report only. No upgrade actions are performed.")
    print(f"Report generated: {output_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
