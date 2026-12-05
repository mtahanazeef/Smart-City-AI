"""Start the Smart City website:  python run_server.py   then open http://localhost:5000"""
from webapp.app import app

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
