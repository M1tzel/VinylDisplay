import os
import tkinter as tk
import pygame
from mutagen import File as MutagenFile
import RPi.GPIO as GPIO

import time
import socket
import subprocess

time.sleep(30)

pygame.mixer.init()

SIGNAL_PIN = 4
SIGNAL_PIN_3 = 3
GPIO.setmode(GPIO.BCM)
GPIO.setup(SIGNAL_PIN, GPIO.OUT)
GPIO.output(SIGNAL_PIN, GPIO.LOW)
GPIO.setup(SIGNAL_PIN_3, GPIO.OUT)
GPIO.output(SIGNAL_PIN_3, GPIO.LOW)

GPIO_INPUTS = {
    17: "Up",
    27: "Down",
    22: "Return"
}

pins = [17, 27, 22]

for pin in pins:
    GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)

print("Monitoring GPIO 17, 27, 22 for 3.3V signal (button press) by polling...")

previous_pin_states = {pin: GPIO.LOW for pin in pins}

IDLE_TIMEOUT = 15
last_input_time = time.time()

def reset_idle_timer():
    global last_input_time
    last_input_time = time.time()

def gpio_event_callback(channel):
    reset_idle_timer()
    class DummyEvent:
        def __init__(self, keysym):
            self.keysym = keysym
    key = GPIO_INPUTS[channel]
    on_key(DummyEvent(key))

def poll_gpio():
    for pin in pins:
        current_state = GPIO.input(pin)
        if current_state == GPIO.HIGH and previous_pin_states[pin] == GPIO.LOW:
            print(f"Found rising edge on GPIO {pin}")
            gpio_event_callback(pin)
            time.sleep(0.2)
        previous_pin_states[pin] = current_state
    root.after(50, poll_gpio)

def set_signal_led(state):
    GPIO.output(SIGNAL_PIN, GPIO.HIGH if state else GPIO.LOW)

def get_base_path():
    return os.path.dirname(os.path.abspath(__file__))

BASE_PATH = get_base_path()
SONGS_PATH = os.path.join(BASE_PATH, "songs")
SOUND_EFFECT_PATH = os.path.join(BASE_PATH, "Sound_Effect.mp3")

songs = os.listdir(SONGS_PATH)
songs = [s for s in songs if not s.lower().endswith("sound_effect.mp3")]

if not songs:
    print("No valid songs found.")
    GPIO.cleanup()
    raise SystemExit("Exiting: No songs to play.")

songs = sorted(songs, key=lambda s: int(s.split()[0]))

try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    ip = s.getsockname()[0]
    s.close()
except Exception:
    ip=None
    print("No ip..")

if ip != None:
    print(ip)
    iptoggle=True
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((ip, 5000))
    server_socket.listen(5)
else:
    iptoggle=False

volume=100
song_index = 0
track_to_play_next = ""
current_playing = False
waiting_to_queue = False
current_song_length = 1
server_active=False

import threading

def handle_client(client_socket):
    global song_index, current_playing, volume, iptoggle
    with client_socket:
        while True:
            data = client_socket.recv(1024)
            if not data:
                break
            message = data.decode("utf-8")
            print("Received:", message)
            reset_idle_timer()
            if message=="iptoggle":
                if iptoggle:
                    iptoggle=False
                else:
                    iptoggle=True
                update_display()
            if message=="volup":
                if volume!=100:
                    volume+=10
                update_display()
            if message=="voldown":
                if volume!=0:
                    volume-=10
                update_display()
            if waiting_to_queue:
                return
            if current_playing:
                if message == "ok":
                    pygame.mixer.music.stop()
                    current_playing = False
                    canvas.pack_forget()
                    set_signal_led(False)
                    update_display()
            else:
                if message == "up":
                    song_index = (song_index - 1) % len(songs)
                    update_display()
                elif message == "down":
                    song_index = (song_index + 1) % len(songs)
                    update_display()
                elif message == "ok":
                    path = os.path.join(SONGS_PATH, songs[song_index])
                    play_song_with_effect(path)

def accept_connections():
    while True:
        client_socket, client_address = server_socket.accept()
        threading.Thread(target=handle_client, args=(client_socket,), daemon=True).start()

root = tk.Tk()
root.config(cursor="none")
root.title("Song Selector")
root.attributes("-fullscreen", True)
root.overrideredirect(True)
root.geometry("{0}x{1}+0+0".format(root.winfo_screenwidth(), root.winfo_screenheight()))
root.configure(bg="black")
center_frame = tk.Frame(root, bg="black")
center_frame.pack(expand=True)

label = tk.Label(center_frame, text="", font=("Lexend", 24), bg="black", fg="white")
label.pack(pady=20)

btsign = tk.Label(root, text="No Connected Device", font=("Lexend", 24), bg="black", fg="blue")
btsign.place(relx=1.0, rely=0.0, anchor="ne")

vol = tk.Label(root, text="", font=("Lexend", 24), bg="black", fg="yellow")
vol.place(relx=0.0, rely=0.0, anchor="nw")

iplabel=tk.Label(root, text="", font=("Lexend", 18), bg="black", fg="white")
iplabel.place(relx=1.0, rely=1.0, anchor="se")

bar_width = 500
bar_height = 20

canvas = tk.Canvas(center_frame, width=bar_width, height=bar_height, bg="black", highlightthickness=0)
canvas.pack_forget()
canvas.create_rectangle(0, 0, bar_width, bar_height, outline="white", width=2)
fill_rect = canvas.create_rectangle(0, 0, 0, bar_height, fill="white", width=0)

timestamp_label = tk.Label(center_frame, text="", font=("Courier", 12), bg="black", fg="white")
timestamp_label.pack(pady=5)

def format_time(seconds):
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{minutes}:{secs:02}"

def get_connected_devices():
    result = subprocess.run(
        ["bluetoothctl", "paired-devices"], capture_output=True, text=True
    )
    devices = []
    for line in result.stdout.splitlines():
        if line.startswith("Device"):
            parts = line.split(" ", 2)
            if len(parts) >= 3:
                mac, name = parts[1], parts[2]
                info = subprocess.run(
                    ["bluetoothctl", "info", mac],
                    capture_output=True,
                    text=True
                )
                if "Connected: yes" in info.stdout:
                    devices.append((name))
    return result

def update_progress():
    if current_playing and not waiting_to_queue:
        elapsed_ms = pygame.mixer.music.get_pos()
        elapsed_sec = elapsed_ms / 1000
        progress_ratio = min(elapsed_sec / current_song_length, 1.0)
        fill_width = int(bar_width * progress_ratio)
        canvas.coords(fill_rect, 0, 0, fill_width, bar_height)
        timestamp_label.config(text=f"{format_time(elapsed_sec)} / {format_time(current_song_length)}")
    else:
        canvas.coords(fill_rect, 0, 0, 0, bar_height)
        timestamp_label.config(text="")
    root.after(500, update_progress)

def play_song_with_effect(song_path):
    global waiting_to_queue, track_to_play_next, current_playing
    waiting_to_queue = True
    current_playing = True
    track_to_play_next = song_path
    pygame.mixer.music.set_volume(volume/200)
    pygame.mixer.music.load(SOUND_EFFECT_PATH)
    set_signal_led(True)
    pygame.mixer.music.play()
    update_display()

def check_music_end():
    global song_index, current_playing, waiting_to_queue, current_song_length
    if waiting_to_queue and not pygame.mixer.music.get_busy():
        waiting_to_queue = False
        pygame.mixer.music.load(track_to_play_next)
        pygame.mixer.music.set_volume(volume/100)
        pygame.mixer.music.play()
        try:
            audio = MutagenFile(track_to_play_next)
            current_song_length = audio.info.length
        except:
            current_song_length = 1
        current_playing = True
        update_display()
        canvas.pack()
        set_signal_led(True)
    elif current_playing and not pygame.mixer.music.get_busy():
        song_index = (song_index + 1) % len(songs)
        next_path = os.path.join(SONGS_PATH, songs[song_index])
        current_playing = False
        pygame.mixer.music.load(next_path)
        pygame.mixer.music.set_volume(volume/100)
        pygame.mixer.music.play()
        try:
            audio = MutagenFile(next_path)
            current_song_length = audio.info.length
        except:
            current_song_length = 1
        current_playing = True
        update_display()
        canvas.pack()
        set_signal_led(True)
    root.after(500, check_music_end)

def seek(event):
    if current_playing and current_song_length > 0:
        click_ratio = event.x / bar_width
        new_time = int(current_song_length * click_ratio)
        pygame.mixer.music.play(start=new_time)

def update_display():
    song_name = songs[song_index][:-5]
    btsign.config(text=f"{get_connected_devices()}")
    pygame.mixer.music.set_volume(volume/100)
    vol.config(text=f"Volume: {volume}%")
    if iptoggle:
        iplabel.config(text=f"{ip}")
    else:
        iplabel.config(text="")
    if current_playing:
        label.config(text=f"Playing: {song_name}", fg="green")
    else:
        label.config(text=f"> {song_name}", fg="white")

def on_key(event):
    global song_index, current_playing, volume
    reset_idle_timer()
    if waiting_to_queue:
        return
    if current_playing:
        if event.keysym == "Return":
            pygame.mixer.music.stop()
            current_playing = False
            canvas.pack_forget()
            set_signal_led(False)
            update_display()
        if event.keysym == "Up":
            if volume!=100:
                volume-=10
            update_display()
        elif event.keysym == "Down":
            if volume!=0:
                volume+=10
            update_display()
    else:
        if event.keysym == "Up":
            song_index = (song_index - 1) % len(songs)
            update_display()
        elif event.keysym == "Down":
            song_index = (song_index + 1) % len(songs)
            update_display()
        elif event.keysym == "Return":
            path = os.path.join(SONGS_PATH, songs[song_index])
            play_song_with_effect(path)

def on_exit():
    pygame.mixer.music.stop()
    set_signal_led(False)
    GPIO.output(SIGNAL_PIN_3, GPIO.LOW)
    GPIO.cleanup()
    root.destroy()

canvas.bind("<Button-1>", seek)
root.bind("<Escape>", lambda e: on_exit())
root.bind("<Up>", on_key)
root.bind("<Down>", on_key)
root.bind("<Return>", on_key)

def idle_check():
    elapsed = time.time() - last_input_time
    if elapsed > IDLE_TIMEOUT and not current_playing:
        GPIO.output(SIGNAL_PIN_3, GPIO.LOW)
    else:
        GPIO.output(SIGNAL_PIN_3, GPIO.HIGH)
    root.after(1000, idle_check)

update_display()
update_progress()
check_music_end()

if not(server_active) and ip!=None:
    threading.Thread(target=accept_connections, daemon=True).start()

root.focus_force()
root.protocol("WM_DELETE_WINDOW", on_exit)

poll_gpio()
idle_check()

root.mainloop()