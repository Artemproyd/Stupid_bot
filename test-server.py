"""
Простой тестовый сервер для проверки
Если он работает - проблема в webapp/app.py
"""

from flask import Flask

app = Flask(__name__)

@app.route('/')
def index():
    return """
    <html>
    <head>
        <title>BeeTeacher Test</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                background: #1a1a2e;
                color: #fff;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
            }
            .container {
                text-align: center;
                padding: 40px;
                background: #16213e;
                border-radius: 20px;
            }
            h1 { color: #ffd700; }
            .status { font-size: 48px; margin: 20px; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🐝 BeeTeacher</h1>
            <div class="status">✅</div>
            <h2>Тестовый сервер работает!</h2>
            <p>Flask запущен корректно</p>
            <p>Порт: 5000</p>
        </div>
    </body>
    </html>
    """

if __name__ == '__main__':
    print("=" * 50)
    print("   🧪 Тестовый сервер BeeTeacher")
    print("=" * 50)
    print()
    print("   🌐 http://localhost:5000")
    print()
    print("   Откройте эту ссылку в браузере")
    print("   Если видите зелёную галочку - всё работает!")
    print()
    print("   Нажмите Ctrl+C для остановки")
    print("=" * 50)
    print()
    
    app.run(host='0.0.0.0', port=5000, debug=True)
