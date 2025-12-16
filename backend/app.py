from flask import Flask, jsonify, render_template, request
from seat_allocator import allocate_seat

app = Flask(__name__, template_folder="../frontend/templates")

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/book", methods=["POST"])
def book():
    user_id = request.json.get("user")
    seat = allocate_seat(user_id)

    if seat:
        return jsonify({"status": "success", "seat": seat})
    return jsonify({"status": "failed", "message": "No seats available"})

if __name__ == "__main__":
    app.run(debug=True)

