import glob
import json
import os
import shutil
import subprocess
import sys


def process_folder(inbox="inbox_pdfs", done="processed", failed="failed"):
    """Run the PRAMAAN workflow on every PDF in the inbox folder."""
    for d in (inbox, done, failed):
        os.makedirs(d, exist_ok=True)

    pdfs = sorted(glob.glob(os.path.join(inbox, "*.pdf")))
    print("PDFs waiting:", len(pdfs))
    results = []

    for pdf in pdfs:
        print("\n=== Processing", pdf)
        proc = subprocess.run(
            [sys.executable, "pramaan_workflow.py", pdf],
            capture_output=True, text=True,
        )
        print(proc.stdout)
        name = os.path.basename(pdf)

        if proc.returncode != 0:
            print("FAILED:", proc.stderr[-500:])
            shutil.move(pdf, os.path.join(failed, name))
            results.append({"pdf": name, "status": "error"})
            continue

        result_json = os.path.splitext(pdf)[0] + "_workflow_result.json"
        with open(result_json) as f:
            res = json.load(f)
        shutil.move(pdf, os.path.join(done, name))
        shutil.move(result_json, os.path.join(done, os.path.basename(result_json)))
        results.append({"pdf": name, "status": res["status"], "message": res["message"]})

    return results