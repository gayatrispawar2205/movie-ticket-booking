import requests

URL = "http://127.0.0.1:5000/book"

for i in range(10):
    response = requests.post(URL, json={"user": f"user{i}"})
    print(response.json())

