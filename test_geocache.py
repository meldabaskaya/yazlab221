from app.processing.geocoder import geocode_location
from app.database import get_geocache_collection
import time

texts = [
    "Akçakoca Mahallesi, İzmit, Kocaeli, Türkiye",
    "Yeni Mahallesi, Körfez, Kocaeli, Türkiye",
    "Cumhuriyet Mahallesi, Kandıra, Kocaeli, Türkiye",
    "Körfez, Kocaeli, Türkiye"
]

for t in texts:
    print(f"Testing: {t}")
    r = geocode_location(t)
    print(f"Result: {r}")
    time.sleep(1)
