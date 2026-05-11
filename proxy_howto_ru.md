# Обход блокировки Telegram для BeeTeacher

## Вариант 1: автоматический подбор публичного proxy

```bash
cd "/home/artem111/Рабочий стол/Stupid_bot/Stupid_bot/111"
PYTHONPATH=".deps:." python3 find_telegram_proxy.py --limit 500 --concurrency 40 --timeout 8 --write-env
./start_with_proxy.sh
```

Если скрипт нашёл рабочий proxy, он сам запишет `TELEGRAM_PROXY_URL` в `.env`.

Минус: публичные proxy часто умирают, тормозят или банятся Telegram.

## Вариант 2: локальный proxy от VPN-клиента

Если установлен NekoRay, V2Ray, Clash, Hiddify, Outline или похожий клиент,
обычно он поднимает локальный SOCKS5:

```text
socks5://127.0.0.1:1080
```

Проверка:

```bash
TELEGRAM_PROXY_URL=socks5://127.0.0.1:1080 PYTHONPATH=".deps:." python3 check_telegram_proxy.py
```

Запуск:

```bash
./start_with_proxy.sh socks5://127.0.0.1:1080
```

## Вариант 3: Telegram Desktop

В Telegram Desktop лучше прописать proxy прямо в самом приложении:

```text
Settings -> Advanced -> Connection type -> Use custom proxy
Type: SOCKS5
Host: 127.0.0.1
Port: 1080 или 9050
```

## Вариант 4: системный GNOME proxy

Включить:

```bash
./enable_system_proxy.sh 127.0.0.1 1080
```

Выключить:

```bash
./disable_system_proxy.sh
```

Системный proxy работает только для приложений, которые читают настройки GNOME.
Telegram Desktop надёжнее настраивать внутри самого Telegram.
