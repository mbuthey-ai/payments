"""Lance l'application : python run.py  puis ouvrir http://127.0.0.1:5001"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    # Port 5001 : le port 5000 est pris par le récepteur AirPlay sur macOS.
    app.run(host="127.0.0.1", port=5001, debug=False)
