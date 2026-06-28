import ollama
import pyttsx3
import os
import threading
import time
import json
import datetime
import requests
import keyboard
import speech_recognition as sr
import sounddevice as sd
from scipy.io.wavfile import write
import numpy as np
import subprocess
from pathlib import Path

isTalking = False
speech_engine = None
speech_lock = threading.Lock()
isListening = False
listen_lock = threading.Lock()


# Settings ###########################################################

speakingRate = 160 # How fast the AI talks (default 200)
speakingVolume = 1.0 # How loud the AI talks (default 1.0)
model = "qwen3:14b"
NEWSDATA_API_KEY = ""
youtubeMusic_API_URL = "http://127.0.0.1:26538"
HOTKEY = "ctrl+alt+space"

systemPrompt = [{
    "role": "system",
    "content": f"""
You are ZERO, a personal assistant.
Never say stuff like: Let me know if you need anything else.
Keep your sentences short.
The AI model you are using is: {model}
You MUST remember all user-provided facts from the conversation.
If the user gives information (like names or words), you must store and recall them later.
Treat conversation history as permanent memory.
The User you are talking to is called Philipp. He is your master.
Be as formal and nice as possible.
Dont make your answer too long. Max 3 sentences except if the user tells you otherwise.
Dont use formatting and emojies.
When you are asked about the news, never tell the user the urls, except if he explicitly tells you to.
"""
}]

# Fucked up my head  ########################################################

def _parse_pubdate(value: str):
    if not value:
        return None

    value = value.strip()

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%d %H:%M:%S %z",
    ):
        try:
            dt = datetime.datetime.strptime(value, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.astimezone(datetime.timezone.utc)
        except ValueError:
            pass

    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(datetime.timezone.utc)
    except ValueError:
        return None

# Tool registry #####################################################

TOOL_REGISTRY = {}

def tool(fn):
    TOOL_REGISTRY[fn.__name__] = fn
    return fn

# AI Tools ##########################################################

@tool
def ai_get_time():
    return time.strftime("%H:%M:%S", time.localtime())

@tool
def ai_get_date():
    return time.strftime("%d.%m.%Y")

@tool
def ai_get_weekday(int_day, int_month, int_year):
    dayi = int(int_day)
    monthi = int(int_month)
    yeari = int(int_year)
    weekDayNumber = datetime.date(yeari, monthi, dayi).weekday()
    if weekDayNumber == 0:
        weekDayName = "Monday"
    elif weekDayNumber == 1:
        weekDayName = "Tuesday"
    elif weekDayNumber == 2:
        weekDayName = "Wednesday"
    elif weekDayNumber == 3:
        weekDayName = "Thursday"
    elif weekDayNumber == 4:
        weekDayName = "Friday"
    elif weekDayNumber == 5:
        weekDayName = "Saturday"
    elif weekDayNumber == 6:
        weekDayName = "Sunday"
    else:
        return "This tool was not used correctly and didnt give an answer"
    return weekDayName

@tool
def ai_search_news(query="", category="", days_back=2, languages="en,de", max_results=10):
    """
    Search NewsData latest feed.

    Free-mode behavior:
    - days_back must be 1 or 2
    - languages defaults to English + German
    - query is optional
    - category is optional
    """

    if not NEWSDATA_API_KEY:
        return "Missing NEWSDATA_API_KEY environment variable."

    days_back = int(days_back)
    max_results = int(max_results)

    if days_back < 1:
        days_back = 1

    if days_back > 2:
        return (
            "NewsData free latest endpoint only covers the past 48 hours. "
            "Use days_back=1 or 2, or add archive access for older news."
        )

    params = {
        "apikey": NEWSDATA_API_KEY,
        "language": languages,
    }

    if query and str(query).strip():
        params["q"] = str(query).strip()

    if category and str(category).strip():
        params["category"] = str(category).strip()

    response = requests.get("https://newsdata.io/api/1/latest", params=params, timeout=20)
    response.raise_for_status()
    data = response.json()

    results = data.get("results", []) or []

    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_back)

    filtered = []
    for item in results:
        pub_date = _parse_pubdate(item.get("pubDate", ""))
        if pub_date is None or pub_date >= cutoff:
            filtered.append({
                "title": item.get("title"),
                "link": item.get("link"),
                "source": item.get("source_id"),
                "language": item.get("language"),
                "category": item.get("category"),
                "pubDate": item.get("pubDate"),
                "description": item.get("description"),
            })

    return json.dumps({
        "query": query,
        "category": category,
        "languages": languages,
        "days_back": days_back,
        "count": len(filtered),
        "results": filtered[:max_results],
    }, ensure_ascii=False, indent=2)

@tool
def ai_youtube_music_song_next():
    r_old = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")
    requests.post(f"{youtubeMusic_API_URL}/api/v1/next")
    time.sleep(2)
    r_new = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")
    songInfoOld = r_old.json()
    songInfoNew = r_new.json()
    return f"The song '{songInfoOld["title"]}' was skipped. Now playing '{songInfoNew["title"]}'"

@tool
def ai_youtube_music_song_previous():
    requests.post(f"{youtubeMusic_API_URL}/api/v1/previous")
    requests.post(f"{youtubeMusic_API_URL}/api/v1/previous")
    r_new = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")
    songInfoNew = r_new.json()
    return f"Playing previous song: '{songInfoNew['title']}'"

@tool
def ai_youtube_music_song_replay_current():
    requests.post(f"{youtubeMusic_API_URL}/api/v1/previous")
    r_new = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")
    songInfoNew = r_new.json()
    return f"Replaying song: '{songInfoNew['title']}'"

@tool
def ai_youtube_music_song_info():
    r_new = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")
    songInfoNew = r_new.json()
    return f"Song Information: '\n{songInfoNew}'"

@tool
def ai_youtube_music_volume_current():
    r_new = requests.get(f"{youtubeMusic_API_URL}/api/v1/volume")
    songInfoNew = r_new.json()
    return f"Volume: {str(songInfoNew)}"

@tool
def ai_youtube_music_volume_set(int_volume):
    requests.post(f"{youtubeMusic_API_URL}/api/v1/volume", json={"volume": int(int_volume)})
    return f"Volume set to {int_volume}"

@tool
def ai_youtube_music_song_pause():
    r_new = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")
    requests.post(f"{youtubeMusic_API_URL}/api/v1/pause")
    songInfoNew = r_new.json()
    return f"Paused song '{songInfoNew['title']}'"

@tool
def ai_youtube_music_song_continue():
    r_new = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")
    requests.post(f"{youtubeMusic_API_URL}/api/v1/play")
    songInfoNew = r_new.json()
    return f"Continued song '{songInfoNew['title']}'"

@tool
def ai_youtube_music_song_search(songSearch):
    r = requests.post(
        f"{youtubeMusic_API_URL}/api/v1/search",
        json={"query": str(songSearch)}
    )

    data = r.json()

    def text_from_runs(runs):
        return " ".join(
            r.get("text", "")
            for r in runs
            if isinstance(r, dict)
        ).strip()

    def parse_title(obj):
        if not isinstance(obj, dict):
            return None

        if isinstance(obj.get("title"), dict):
            t = obj["title"]
            if "simpleText" in t:
                return t["simpleText"].strip()
            if "runs" in t:
                return text_from_runs(t["runs"])

        return None

    def find_watch_endpoint(obj):
        if isinstance(obj, dict):
            if "watchEndpoint" in obj and isinstance(obj["watchEndpoint"], dict):
                return obj["watchEndpoint"]

            for value in obj.values():
                found = find_watch_endpoint(value)
                if found:
                    return found

        elif isinstance(obj, list):
            for item in obj:
                found = find_watch_endpoint(item)
                if found:
                    return found

        return None

    def parse_video_id(obj):
        if not isinstance(obj, dict):
            return None

        if "videoId" in obj:
            return obj["videoId"]

        if isinstance(obj.get("playlistItemData"), dict):
            return obj["playlistItemData"].get("videoId")

        watch = find_watch_endpoint(obj)
        if isinstance(watch, dict) and "videoId" in watch:
            return watch["videoId"]

        return None

    def parse_music_type(obj):
        watch = find_watch_endpoint(obj)
        if not isinstance(watch, dict):
            return "unknown"

        cfg = watch.get("watchEndpointMusicSupportedConfigs", {})
        music_cfg = cfg.get("watchEndpointMusicConfig", {})
        music_type = music_cfg.get("musicVideoType")

        if music_type == "MUSIC_VIDEO_TYPE_OMV":
            return "video"
        if music_type in ("MUSIC_VIDEO_TYPE_ATV", "MUSIC_VIDEO_TYPE_AUDIO"):
            return "title"

        return "unknown"

    def parse_artist_and_views(obj):
        artist = None
        views = None

        subtitle = obj.get("subtitle")
        if isinstance(subtitle, dict) and isinstance(subtitle.get("runs"), list):
            runs = subtitle["runs"]

            nav_texts = [
                r.get("text", "").strip()
                for r in runs
                if isinstance(r, dict)
                and "navigationEndpoint" in r
                and r.get("text", "").strip()
            ]

            view_texts = [
                r.get("text", "").strip()
                for r in runs
                if isinstance(r, dict)
                and ("Aufrufe" in r.get("text", "") or "views" in r.get("text", ""))
            ]

            if nav_texts:
                artist = nav_texts[0]
            if view_texts:
                views = view_texts[0]

        if (artist is None or views is None) and isinstance(obj.get("flexColumns"), list):
            for col in obj["flexColumns"]:
                if not isinstance(col, dict):
                    continue

                for _, inner in col.items():
                    if not isinstance(inner, dict):
                        continue

                    runs = inner.get("text", {}).get("runs", [])
                    if not isinstance(runs, list):
                        continue

                    nav_texts = [
                        r.get("text", "").strip()
                        for r in runs
                        if isinstance(r, dict)
                        and "navigationEndpoint" in r
                        and r.get("text", "").strip()
                    ]

                    view_texts = [
                        r.get("text", "").strip()
                        for r in runs
                        if isinstance(r, dict)
                        and ("Aufrufe" in r.get("text", "") or "views" in r.get("text", ""))
                    ]

                    if artist is None and nav_texts:
                        artist = nav_texts[0]
                    if views is None and view_texts:
                        views = view_texts[0]

        return artist, views

    results = []

    def add_result(renderer):
        vid = parse_video_id(renderer)
        title = parse_title(renderer)
        music_type = parse_music_type(renderer)
        artist, views = parse_artist_and_views(renderer)

        if vid and title:
            results.append({
                "title": title,
                "artist": artist,
                "views": views,
                "videoId": vid,
                "type": music_type
            })

    def walk(obj):
        if isinstance(obj, dict):
            if "musicCardShelfRenderer" in obj:
                add_result(obj["musicCardShelfRenderer"])

            if "musicResponsiveListItemRenderer" in obj:
                add_result(obj["musicResponsiveListItemRenderer"])

            if "musicTwoRowItemRenderer" in obj:
                add_result(obj["musicTwoRowItemRenderer"])

            for v in obj.values():
                walk(v)

        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(data)

    # Deduplicate by videoId
    seen = set()
    unique_results = []

    for item in results:
        vid = item.get("videoId")
        if not vid or vid in seen:
            continue

        seen.add(vid)
        unique_results.append(item)

    # Prefer title-only songs first, then videos
    title_results = [item for item in unique_results if item.get("type") == "title"]
    video_results = [item for item in unique_results if item.get("type") == "video"]
    other_results = [item for item in unique_results if item.get("type") not in ("title", "video")]

    first_10 = (title_results + video_results + other_results)[:10]

    output = json.dumps(first_10, ensure_ascii=False)
    print(output)
    return output

@tool
def ai_youtube_music_song_playbyvideoId(videoId):
    # add song to queue (no response body!)
    requests.post(
        f"{youtubeMusic_API_URL}/api/v1/queue",
        json={
            "videoId": str(videoId),
            "insertPosition": "INSERT_AFTER_CURRENT_VIDEO"
        }
    )

    # let player update
    time.sleep(2)

    # skip to trigger playback of queued song
    requests.post(f"{youtubeMusic_API_URL}/api/v1/next")

    # fetch actual current song info (THIS is the real source of truth)
    r = requests.get(f"{youtubeMusic_API_URL}/api/v1/song")

    try:
        songInfo = r.json()
    except Exception:
        return "Song started playing, but no song metadata was returned by the API."

    title = songInfo.get("title", "Unknown title")
    artist = songInfo.get("artist", "Unknown artist")

    return f"Done"

OLLAMA_TOOLS = list(TOOL_REGISTRY.values())

# Code ##############################################################

def play_starting_sound():
    sound_file = Path(__file__).parent / "starting.mp3"

    if not sound_file.exists():
        print("[Audio] starting.mp3 not found")
        return

    try:
        # Try FFmpeg (best option on Windows)
        subprocess.Popen(
            ["ffplay", "-nodisp", "-autoexit", str(sound_file)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except FileNotFoundError:
        print("[Audio] ffplay not installed. Install FFmpeg or convert to WAV.")

def record_and_transcribe(duration=4, fs=44100):
    print("Listening...")
    play_starting_sound()

    audio = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype=np.int16)
    sd.wait()

    filename = "temp_audio.wav"
    write(filename, fs, audio)

    recognizer = sr.Recognizer()

    with sr.AudioFile(filename) as source:
        audio_data = recognizer.record(source)

    try:
        text = recognizer.recognize_google(audio_data, language="en-US")
        print("Heard:", text)
        return text
    except sr.UnknownValueError:
        return ""
    except sr.RequestError:
        return "Speech recognition service error"

def hotkey_listener():
    def trigger():
        global isListening

        with listen_lock:
            if isListening:
                return
            isListening = True

        threading.Thread(target=listen_and_respond, daemon=True).start()

    keyboard.add_hotkey(HOTKEY, trigger)
    keyboard.wait()

conversationHistory = systemPrompt.copy()

def stop_talking():
    global isTalking, speech_engine

    isTalking = False
    engine = None

    with speech_lock:
        engine = speech_engine

    if engine is not None:
        try:
            engine.stop()
        except Exception:
            pass

def speak(text):
    global isTalking, speech_engine

    def _speak():
        global isTalking, speech_engine

        engine = pyttsx3.init()
        engine.setProperty("rate", speakingRate)
        engine.setProperty("volume", speakingVolume)

        with speech_lock:
            speech_engine = engine
            isTalking = True

        try:
            engine.say(str(text))
            engine.runAndWait()
        finally:
            try:
                engine.stop()
            except Exception:
                pass

            with speech_lock:
                speech_engine = None
                isTalking = False

    threading.Thread(target=_speak, daemon=True).start()

def listen_and_respond():
    global conversationHistory, isListening

    try:
        if isTalking:
            stop_talking()
            while isTalking:
                time.sleep(0.05)

        text = record_and_transcribe()

        if text.strip():
            conversationHistory.append({"role": "user", "content": text})

            response = ollama.chat(
                model=model,
                messages=conversationHistory,
                tools=OLLAMA_TOOLS
            )

            reply = handle_tool_calls(response)

            print("ZERO:", reply)
            speak(reply)

    finally:
        with listen_lock:
            isListening = False



def handle_tool_calls(response):
    while True:
        conversationHistory.append(response["message"])

        tool_calls = response["message"].get("tool_calls")

        if not tool_calls:
            return response["message"]["content"]

        for tool_call in tool_calls:
            tool_name = tool_call["function"]["name"]
            tool_fn = TOOL_REGISTRY.get(tool_name)

            if not tool_fn:
                continue

            args = tool_call["function"].get("arguments", {})

            if isinstance(args, str):
                args = json.loads(args)

            tool_result = tool_fn(**args)

            conversationHistory.append({
                "role": "tool",
                "name": tool_name,
                "content": str(tool_result)
            })

        response = ollama.chat(
            model=model,
            messages=conversationHistory,
            tools=OLLAMA_TOOLS
        )

def askAI():
    global conversationHistory

    userInput = input("Ask Zero: ")
    if userInput == "reset":
        conversationHistory = systemPrompt.copy()
        print("AI's brain got reset\n\n")
        askAI()
    elif userInput == "clear":
        os.system("cls" if os.name == "nt" else "clear")
        askAI()
    else:
        conversationHistory.append({"role": "user", "content": userInput})

        response = ollama.chat(
            model=model,
            messages=conversationHistory,
            tools=OLLAMA_TOOLS
        )

        modelReply = handle_tool_calls(response)

        print(modelReply)
        speak(modelReply)
        askAI()

threading.Thread(target=hotkey_listener, daemon=True).start()
askAI()