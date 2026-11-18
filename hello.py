from datetime import datetime

hour = datetime.now().hour
appearance = "day" if 7 <= hour < 19 else "night"
print(f"It is {hour}:00, so Chopper should look like {appearance}.")
