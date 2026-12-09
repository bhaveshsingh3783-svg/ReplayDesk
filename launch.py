"""Local launcher. Starts the service before opening its browser tab."""
import os
import sys
import threading
import webbrowser
import app

if sys.version_info < (3,10):
    raise SystemExit("ReplayDesk requires Python 3.10 or later.")
if __name__=="__main__":
    url="http://127.0.0.1:"+os.getenv("PORT","8765")+"/workspace"
    threading.Timer(1.2,webbrowser.open,args=(url,)).start()
    app.main()
