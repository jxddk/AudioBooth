import json, os, pathlib, re, secrets, shutil, subprocess, sys, time, urllib.request

app, abs_dir, runtime, device = sys.argv[1:]
BASE = "http://127.0.0.1:13378"
work = pathlib.Path(os.environ["RUNNER_TEMP"]) / "work"
work.mkdir()
work = work.resolve()
token = None


def call(method, path, body=None):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    request = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(), headers, method=method)
    data = urllib.request.urlopen(request, timeout=60).read()
    try:
        return json.loads(data)
    except ValueError:
        return data.decode()


def simctl(*arguments, **options):
    return subprocess.run(["xcrun", "simctl", *arguments], check=True, text=True, capture_output=True, **options).stdout.strip()


def serve():
    env = os.environ | {"REACT_CLIENT_PATH": f"{abs_dir}/client-react", "SOURCE": "local", "ROUTER_BASE_PATH": ""}
    env |= {"FFMPEG_PATH": shutil.which("ffmpeg"), "FFPROBE_PATH": shutil.which("ffprobe")}
    log = open(work / "abs.log", "a")
    command = ["node", "dist-server/index.js", "--port", "13378", "--host", "127.0.0.1", "--config", str(work / "config"), "--metadata", str(work / "metadata")]
    process = subprocess.Popen(command, cwd=abs_dir, env=env, stdout=log, stderr=log)
    for _ in range(120):
        try:
            urllib.request.urlopen(BASE + "/status", timeout=2)
            return process
        except OSError:
            time.sleep(1)
    sys.exit((work / "abs.log").read_text()[-3000:])


def make(path, title, album):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(work / "tone.mp3"), "-c", "copy", "-metadata", f"title={title}", "-metadata", f"album={album}", str(path)], check=True)


tone = ["-f", "lavfi", "-i", "sine=frequency=330:sample_rate=16000:duration=3600", "-b:a", "24k"]
subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *tone, str(work / "tone.mp3")], check=True)
shows = {"Podcast A": ["Fresh", "Faked", "Further along", "Opened", "Downloaded", "Timer"], "Podcast B": ["Finished", "Finished too"]}
for show, titles in shows.items():
    for title in titles:
        make(work / "podcasts" / show / f"{title}.mp3", title, show)
make(work / "books" / "Book" / "Book.mp3", "Book", "Book")

server = serve()
password = secrets.token_hex(12)
call("POST", "/init", {"newRoot": {"username": "root", "password": password}})
user = call("POST", "/login", {"username": "root", "password": password})["user"]
token = user["accessToken"]
ids = {}
for kind, folder in [("podcast", "podcasts"), ("book", "books")]:
    library = call("POST", "/api/libraries", {"name": folder, "folders": [{"fullPath": str(work / folder)}], "mediaType": kind, "icon": "database", "provider": "google" if kind == "book" else "itunes"})
    call("POST", f"/api/libraries/{library['id']}/scan")
    for _ in range(60):
        for item in call("GET", f"/api/libraries/{library['id']}/items")["results"]:
            if kind == "book":
                ids["Book"] = [item["id"]]
            else:
                for episode in call("GET", f"/api/items/{item['id']}?expanded=1")["media"]["episodes"]:
                    ids[episode["title"]] = [item["id"], episode["id"]]
        if len(ids) == (8 if kind == "podcast" else 9):
            break
        time.sleep(1)
assert len(ids) == 9, ids

for title, seconds in {"Faked": 900, "Further along": 3000, "Opened": 700, "Finished": 3600, "Finished too": 3600}.items():
    call("PATCH", "/api/me/progress/" + "/".join(ids[title]), {"currentTime": seconds, "duration": 3600, "progress": seconds / 3600, "isFinished": seconds == 3600})
key = call("POST", "/api/api-keys", {"name": "test", "userId": user["id"], "isActive": True})["apiKey"]["apiKey"]

runtimes = json.loads(simctl("list", "runtimes", "-j"))["runtimes"]
identifier = next(r["identifier"] for r in runtimes if r["version"].startswith(runtime) and r["platform"] == "iOS")
udid = simctl("create", "test", device, identifier)
simctl("boot", udid)
simctl("bootstatus", udid, "-b")
simctl("install", udid, app)
bundle = subprocess.run(["defaults", "read", f"{app}/Info", "CFBundleIdentifier"], check=True, text=True, capture_output=True).stdout.strip()
print(f"=== {device}, iOS {runtime}", flush=True)

failed = False
for phase, wanted in {"main": 14, "relaunch": 1, "offline": 1}.items():
    if phase == "offline":
        server.terminate()
        server.wait()
    log = work / f"{phase}.log"
    env = os.environ | {"SIMCTL_CHILD_TEST_PHASE": phase, "SIMCTL_CHILD_TEST_KEY": key, "SIMCTL_CHILD_TEST_SERVER": BASE, "SIMCTL_CHILD_TEST_IDS": json.dumps(ids)}
    with open(log, "w") as out:
        process = subprocess.Popen(["xcrun", "simctl", "launch", "--console-pty", "--terminate-running-process", udid, bundle], env=env, stdout=out, stderr=out)
        for _ in range(1200):
            text = log.read_text(errors="replace")
            if re.search("SHORTCUT-TEST (DONE|ERROR)", text) or process.poll() is not None:
                break
            time.sleep(1)
    text = log.read_text(errors="replace")
    subprocess.run(["xcrun", "simctl", "io", udid, "screenshot", str(work / f"{phase}.png")], capture_output=True)
    lines = re.findall("SHORTCUT-TEST (.*)", text)
    print(f"--- {phase}", *lines, sep="\n", flush=True)
    passes = sum(line.startswith("PASS") for line in lines)
    if passes != wanted or "DONE" not in [line.strip() for line in lines]:
        failed = True
        print(f"expected {wanted} passes, got {passes}; app ended: {process.poll()}\n" + "\n".join(text.splitlines()[-40:]), flush=True)
    if phase == "relaunch":
        time.sleep(3)
        for s in sorted(call("GET", "/api/me/listening-sessions?itemsPerPage=50")["sessions"], key=lambda s: s["startedAt"]):
            print("server saw", s["displayTitle"], "from", round(s["startTime"]), "to", round(s["currentTime"]))
    process.terminate()
    subprocess.run(["xcrun", "simctl", "terminate", udid, bundle], capture_output=True)
simctl("shutdown", udid)
sys.exit(failed)
