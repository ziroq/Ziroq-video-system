import json
import pathlib
import sys

def main(path):
    data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    for key in ("project_id", "title", "thumbnail_text", "hook", "scenes"):
        if not data.get(key):
            raise SystemExit(f"Missing project field: {key}")
    if len(data["scenes"]) < 8:
        raise SystemExit("A documentary needs at least 8 directed scenes.")
    for i, scene in enumerate(data["scenes"], 1):
        for key in ("narration", "caption", "visual"):
            if not scene.get(key):
                raise SystemExit(f"Scene {i} is missing {key}.")
    print(f"VALID: {data['project_id']} | {len(data['scenes'])} directed scenes")
    print(f"TITLE: {data['title']}\nHOOK: {data['hook']}\nTHUMBNAIL: {data['thumbnail_text']}")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "projects/moon_recession/project.json")
