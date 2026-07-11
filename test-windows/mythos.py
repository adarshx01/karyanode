Keep your AI benefits at 74% off … Your free-of-charge trial ends on 16 Jul. Claim this offer now and pay nothing until your trial ends.
1
100%
import speech_recognition as sr
import pyttsx3
import datetime
import os
import webbrowser
import pyautogui
import time
import sounddevice as sd
import numpy as np
import scipy.io.wavfile as wav
import threading
from flask import Flask, jsonify, request
from flask_cors import CORS
import google.generativeai as genai
import traceback

# --- CONFIGURATION & STATE ---
app = Flask(__name__)
CORS(app)

current_state = {
    "status": "online",
    "user_text": "Waiting for command...",
    "mythos_text": "Systems initialized.",
    "logs": [],
    "api_key_set": False
}

command_lock = threading.Lock()
model = None

SYSTEM_INSTRUCTION = (
    "You are Mythos, a voice-controlled agentic PC assistant that controls the user's Windows PC. "
    "You are fully audio-based and voice-capable: the user speaks to you (their speech is transcribed to text), "
    "and your text responses are read out loud back to the user via a text-to-speech engine. "
    "If the user asks if you can hear them, if you are audio-based, or if you can speak, answer yes! "
    "You have access to tools that can run terminal commands in PowerShell and execute arbitrary Python code. "
    "Use these tools step-by-step to fulfill the user's command. "
    "If a task requires multiple steps, call the tools sequentially. "
    "You can use the 'run_python_code' tool to automate GUI tasks with pyautogui, control applications, or perform complex tasks. "
    "When you have completed the user's request, give a summary of the actions taken in a natural, spoken style. "
    "Do not include markdown formatting, bullet points, or code blocks in your final spoken response. Keep the speech short, clean, and conversational. "
    "Always assume PowerShell is running in the user's workspace directory unless specified."
)

# --- HELPER FUNCTIONS ---
def log_action(message):
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] LOG: {message}")
    current_state["logs"].append({
        "timestamp": timestamp,
        "message": message
    })

def update_ui(status=None, user_text=None, mythos_text=None):
    if status: current_state["status"] = status
    if user_text is not None: current_state["user_text"] = user_text
    if mythos_text is not None: current_state["mythos_text"] = mythos_text

# --- TTS ENGINE ---
speech_lock = threading.Lock()

def speak(audio):
    """Makes Mythos speak and updates UI."""
    with speech_lock:
        update_ui(status="speaking", mythos_text=audio)
        print(f"Mythos: {audio}")
        try:
            engine = pyttsx3.init('sapi5')
            voices = engine.getProperty('voices')
            engine.setProperty('voice', voices[0].id)
            engine.setProperty('rate', 200)
            engine.say(audio)
            engine.runAndWait()
            del engine
        except Exception as e:
            print(f"TTS error: {e}")
        update_ui(status="online")


# --- TOOLS DEFINITIONS ---
def run_terminal_command(command: str) -> str:
    """Executes a command in Windows PowerShell and returns stdout and stderr."""
    import subprocess
    log_action(f"Running PowerShell command: {command}")
    try:
        result = subprocess.run(["powershell", "-Command", command], capture_output=True, text=True, timeout=30)
        out = result.stdout
        err = result.stderr
        output = []
        if out: output.append(f"STDOUT:\n{out}")
        if err: output.append(f"STDERR:\n{err}")
        res = "\n".join(output) if output else "Command completed with no output."
        log_action(f"PowerShell command finished (Exit Code {result.returncode})")
        return res
    except Exception as e:
        log_action(f"PowerShell command failed: {e}")
        return f"Error executing command: {str(e)}"

def run_python_code(code: str) -> str:
    """Executes arbitrary Python code and returns the output (stdout/stderr). Useful for pyautogui automation, imports, file operations."""
    import sys
    from io import StringIO
    log_action("Executing Python code block...")
    
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    redirected_output = StringIO()
    redirected_error = StringIO()
    sys.stdout = redirected_output
    sys.stderr = redirected_error
    
    try:
        local_vars = {}
        # Pre-import common libraries for convenience
        import pyautogui
        import webbrowser
        import time
        import os
        import sys
        local_vars['pyautogui'] = pyautogui
        local_vars['webbrowser'] = webbrowser
        local_vars['time'] = time
        local_vars['os'] = os
        local_vars['sys'] = sys
        
        exec(code, globals(), local_vars)
        
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        
        out = redirected_output.getvalue()
        err = redirected_error.getvalue()
        output = []
        if out: output.append(f"STDOUT:\n{out}")
        if err: output.append(f"STDERR:\n{err}")
        res = "\n".join(output) if output else "Python code executed successfully with no output."
        log_action("Python code executed successfully.")
        return res
    except Exception as e:
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        err = redirected_error.getvalue()
        log_action(f"Python code failed: {e}")
        return f"Error executing Python code: {str(e)}\nSTDERR:\n{err}"

def open_url(url: str) -> str:
    """Opens the specified URL in the default web browser."""
    import webbrowser
    log_action(f"Opening browser URL: {url}")
    try:
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
        webbrowser.open(url)
        return f"Opened URL {url} in browser."
    except Exception as e:
        log_action(f"Failed to open URL: {e}")
        return f"Error opening URL: {str(e)}"

def read_text_file(filepath: str) -> str:
    """Reads the contents of a text file."""
    log_action(f"Reading file: {filepath}")
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        log_action(f"Failed to read file: {e}")
        return f"Error reading file: {str(e)}"

def write_text_file(filepath: str, content: str) -> str:
    """Writes or overwrites text content to a file."""
    log_action(f"Writing file: {filepath}")
    try:
        # Ensure directory exists
        dirpath = os.path.dirname(filepath)
        if dirpath:
            os.makedirs(dirpath, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully wrote content to {filepath}."
    except Exception as e:
        log_action(f"Failed to write file: {e}")
        return f"Error writing file: {str(e)}"

# --- GEMINI CLIENT INITIALIZATION ---
def initialize_gemini(api_key):
    global model, current_state
    if not api_key:
        current_state["api_key_set"] = False
        return False
    try:
        genai.configure(api_key=api_key)
        # Register tools
        model = genai.GenerativeModel(
            model_name='gemini-flash-latest',
            tools=[run_terminal_command, run_python_code, open_url, read_text_file, write_text_file],
            system_instruction=SYSTEM_INSTRUCTION
        )
        # Run a quick test to make sure the key works
        response = model.generate_content("API key check.")
        if response:
            current_state["api_key_set"] = True
            log_action("Gemini brain successfully initialized and verified.")
            return True
    except Exception as e:
        print(f"Failed to initialize Gemini: {e}")
        log_action(f"Initialization failed: {e}")
        current_state["api_key_set"] = False
        return False

def load_api_key():
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("GEMINI_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None

def save_api_key(api_key):
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    with open(env_path, "w", encoding="utf-8") as f:
        f.write(f"GEMINI_API_KEY={api_key}\n")
    log_action("API key saved to local .env configuration.")

# --- CORE AGENT LOOP ---
def process_command(query):
    global model, current_state
    if not model or not current_state["api_key_set"]:
        speak("I cannot process your command because my intelligence brain is not initialized. Please set a valid API key in the dashboard.")
        return
    
    update_ui(status="thinking", user_text=query, mythos_text="Processing your request...")
    current_state["logs"] = []
    log_action(f"Received request: '{query}'")
    
    try:
        # Start a chat session with automatic tool/function calling enabled
        chat = model.start_chat(enable_automatic_function_calling=True)
        response = chat.send_message(query)
        
        reply = response.text
        if not reply:
            reply = "I have successfully completed the operations."
        
        update_ui(mythos_text=reply)
        log_action("All operations completed successfully.")
        speak(reply)
    except Exception as e:
        print(f"Error processing command: {e}")
        traceback.print_exc()
        log_action(f"Execution Error: {str(e)}")
        speak("I'm sorry Sir, I encountered an error while processing that command.")

# --- SPEECH RECOGNITION ---
def takeCommand():
    fs = 44100
    seconds = 6 # Expanded for more complex commands
    
    update_ui(status="listening", user_text="Listening...")
    print("Listening...")
    
    try:
        myrecording = sd.rec(int(seconds * fs), samplerate=fs, channels=1, dtype='int16')
        sd.wait()
    except Exception as e:
        update_ui(status="error", mythos_text="Microphone capture failed.")
        log_action(f"Microphone error: {e}")
        return "None"
    
    temp_filename = "temp_voice.wav"
    wav.write(temp_filename, fs, myrecording)
    
    r = sr.Recognizer()
    try:
        with sr.AudioFile(temp_filename) as source:
            audio = r.record(source)
        
        update_ui(status="thinking", user_text="Recognizing speech...")
        query = r.recognize_google(audio, language='en-in')
        update_ui(user_text=query)
        print(f"User voice said: {query}\n")
        return query.lower()
    except Exception:
        update_ui(status="online", user_text="No command detected.")
        return "None"
    finally:
        if os.path.exists(temp_filename): 
            try:
                os.remove(temp_filename)
            except Exception:
                pass

def wishMe():
    hour = int(datetime.datetime.now().hour)
    if hour >= 0 and hour < 12:
        speak("Good Morning Sir!")
    elif hour >= 12 and hour < 18:
        speak("Good Afternoon Sir!")
    else:
        speak("Good Evening Sir!")
    
    if current_state["api_key_set"]:
        speak("Mythos system is fully online and ready for commands.")
    else:
        speak("Mythos system is online, but my AI brain needs a Gemini API key. Please enter it in the dashboard.")

# --- BACKGROUND RUNNERS ---
def continuous_listener():
    # Wait for API key initialization
    while not current_state["api_key_set"]:
        time.sleep(2)
        
    wishMe()
    while True:
        if current_state["status"] == "online" and not command_lock.locked():
            with command_lock:
                query = takeCommand()
                if query and query != "none":
                    process_command(query)
                    speak("Any other instructions, Sir?")
        time.sleep(1)

# --- FLASK ENDPOINTS ---
@app.route('/state', methods=['GET'])
def get_state():
    return jsonify(current_state)

@app.route('/set_api_key', methods=['POST'])
def set_api_key():
    data = request.get_json()
    if not data or 'api_key' not in data:
        return jsonify({"success": False, "error": "API Key is missing."}), 400
    
    key = data['api_key'].strip()
    success = initialize_gemini(key)
    if success:
        save_api_key(key)
        return jsonify({"success": True, "message": "API Key saved and validated successfully."})
    else:
        return jsonify({"success": False, "error": "Invalid API Key or connection issue."}), 400

@app.route('/send_command', methods=['POST'])
def send_command():
    data = request.get_json()
    if not data or 'command' not in data:
        return jsonify({"success": False, "error": "Command is missing."}), 400
    
    command = data['command'].strip()
    if not command:
        return jsonify({"success": False, "error": "Command cannot be empty."}), 400
        
    # Process the command asynchronously
    def worker():
        with command_lock:
            process_command(command)
            speak("Any other instructions, Sir?")
            
    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"success": True, "message": "Command queued for execution."})

@app.route('/trigger_listen', methods=['POST'])
def trigger_listen():
    # Process voice command manually triggered from the UI
    def worker():
        with command_lock:
            query = takeCommand()
            if query and query != "none":
                process_command(query)
                speak("Any other instructions, Sir?")
            else:
                speak("I didn't catch that, Sir.")
                
    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"success": True, "message": "Listening triggered."})

def run_flask():
    app.run(port=5000, debug=False, use_reloader=False)

if __name__ == "__main__":
    # Load API key initially
    api_key = load_api_key()
    if api_key:
        initialize_gemini(api_key)
        
    # Start Flask API
    threading.Thread(target=run_flask, daemon=True).start()
    
    # Start continuous listener in a background thread
    threading.Thread(target=continuous_listener, daemon=True).start()
    
    # Keep the main thread alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Shutting down Mythos system...")