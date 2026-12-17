# Fire and human detection with YOLOv9

Live camera detection with a Flask dashboard, login and admin approval, logs, snapshots, and smart email alerts.

## Run (Windows, Python 3.11)
    py -3.11 -m venv venv
    .\venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env
    python app.py
Set ADMIN_PASSWORD in .env before the first run (or use the one printed in the terminal), then open http://127.0.0.1:5000 and sign in as `admin`.
The person model downloads on first run.

## Fire model (required for fire detection)
1. Get a fire dataset in YOLO format (for example from Roboflow Universe or Kaggle). The class must be named `fire` or `flame`.
2. Train in Google Colab: `python train.py --data data.yaml`
3. Copy `best.pt` to `models/fire.pt` and restart.

## Smart email and SMS alerts
For SMS, add your Twilio keys to .env, enter one alert phone in Settings and turn SMS on.
Add EMAIL_SENDER and a Gmail app password to .env. In Settings, enter one alert email, turn alerts on and send a test.
The email has the camera photo and a risk level:
- WARNING: fire only
- HIGH: people present, or fire growing
- CRITICAL: a person near the fire, or people present while fire grows

You get one email per incident, and another only if the risk level rises.
"Near" is measured on the camera image, so it is an estimate and not a real distance.

This is a learning project, not a replacement for certified fire alarms.

## Evaluation
    python evaluate.py --data data.yaml --negatives no_fire_images
Your data.yaml needs a `test:` split that was not used for training. Put lamps, sunlight, sunsets and orange objects in `no_fire_images`.
Results are saved to `evaluation.md`. Curves and the confusion matrix are in the `runs` folder.
The false alarm test checks single images; the live app also needs 3 frames in a row before it alerts.
