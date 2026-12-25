"""A quick check that a RUNNING server works, from start to end.

    python scripts/smoke_test.py
    python scripts/smoke_test.py --url https://your-app.onrender.com --image photo.jpg

"Smoke test": switch it on and see if smoke comes out. pytest checks the
details without a server; this checks the real thing, also after a deploy.

It creates one real report ("Smoke test"), which stays in the database.
"""

import argparse
import sys
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image


def make_photo() -> bytes:
    """A plain grey picture, for when you don't give a photo."""
    file = BytesIO()
    Image.new("RGB", (640, 480), "grey").save(file, "JPEG")
    return file.getvalue()


def check(name: str, response: httpx.Response, status_code: int, *keys: str) -> dict:
    """Print PASS, or print FAIL and stop. Returns the JSON answer."""
    if response.status_code == status_code:
        answer = response.json()
        missing = [key for key in keys if key not in answer]
        if not missing:
            print(f"PASS  {name}")
            return answer
        problem = f"missing in the answer: {missing}"
    else:
        problem = f"expected {status_code}, got {response.status_code}: {response.text[:200]}"
    print(f"FAIL  {name}  ({problem})")
    sys.exit(1)  # 1 tells the terminal that something went wrong


def main() -> None:
    parser = argparse.ArgumentParser(description="Check a running CivicLens server.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--image", help="a photo to send (default: a plain grey picture)")
    args = parser.parse_args()

    photo = Path(args.image).read_bytes() if args.image else make_photo()
    files = {"image": ("photo.jpg", photo)}

    # A sleeping Render server needs about a minute to wake up.
    with httpx.Client(base_url=args.url, timeout=120) as client:
        try:
            health = check("health", client.get("/health"), 200, "status", "service", "version")
        except httpx.ConnectError:
            print(f"FAIL  health  (no server at {args.url}. Did you start uvicorn?)")
            sys.exit(1)
        print(f"      version {health['version']}")

        found = check(
            "detect", client.post("/api/v1/detect", files=files), 200,
            "detections", "annotated_image", "image_width", "image_height", "gps",
        )
        print(f"      the AI found: {[item['category'] for item in found['detections']] or 'nothing'}")

        form = {
            "latitude": 30.901,
            "longitude": 75.857,
            "location_source": "manual",
            "description": "Smoke test",
            # Only used if the AI finds nothing, so this also works without a model.
            "category_override": "pothole",
        }
        report = check(
            "create", client.post("/api/v1/reports", files=files, data=form), 201,
            "tracking_id", "severity_score", "priority", "possible_duplicates",
        )
        tracking_id = report["tracking_id"]
        print(f"      {tracking_id}, severity {report['severity_score']} ({report['priority']})")

        check("get", client.get(f"/api/v1/reports/{tracking_id}"), 200, "history", "image_url")

        listed = check("list", client.get("/api/v1/reports"), 200, "items", "total")
        if tracking_id not in [item["tracking_id"] for item in listed["items"]]:
            print("FAIL  list  (the new report is not in the list)")
            sys.exit(1)

    print("All good.")


if __name__ == "__main__":
    main()
