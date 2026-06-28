# ZERO

A local AI voice assistant built in Python.

ZERO runs completely on your own machine using Ollama, supports voice input and text-to-speech, and can interact with external services through a tool system. It is designed to be fast, extensible, and privacy-friendly.

## Features

* Local LLM support through Ollama
* Voice activation using a configurable hotkey
* Speech recognition
* Text-to-speech responses
* Function calling (tools)
* YouTube Music control
* News search
* Conversation memory during runtime
* Easily extendable tool system

## Requirements

* Python 3.11+
* Ollama
* FFmpeg (`ffplay`) for startup sounds

## Installation

Download the [Latest Release](https://github.com/Pizzakopf/Zero/releases/latest).
Extract it.
Install the required packages:

```bash
pip install -r requirements.txt
```


Download Ollama and pull and serve a model:

```bash
ollama pull <model>
ollama serve
```


Then configure the settings in main.py.
Run main.py and enjoy.


## Configuration

Open `main.py` and adjust the settings at the top of the file.

Example:

```python
model = "qwen3:14b"
HOTKEY = "ctrl+alt+space"
speakingRate = 160
```

If you want news support, create an API key from NewsData.io and set:

```python
NEWSDATA_API_KEY = "YOUR_API_KEY"
```

For YouTube Music integration, make sure you have this [Youtube Music Desktop App (Pear-Desktop)](https://github.com/Pizzakopf/Zero/releases/latest), and have the plugin 'API Server [Beta]' enabled.

## Available Tools

Current built-in tools include:

* Current date and time
* Weekday calculation
* News search
* YouTube Music playback
* Song search
* Skip / previous / replay
* Pause and resume playback
* Song information

Adding new tools is simple:

```python
@tool
def ai_example():
    return "Hello!"
```

The function is automatically available to the AI.

## Project Structure

```
zero/
├── main.py
├── requirements.txt
└── starting.mp3
```
