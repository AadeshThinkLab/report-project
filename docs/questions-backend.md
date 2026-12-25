# 30 questions judges may ask (backend and AI)

Say the answers in your own words. If you don't know something, say "we didn't
measure that". That is much better than a guess.

**Numbers to add after the training** are marked with 📝. Take them only from
[evaluation.md](evaluation.md).

## The backend

**1. What happens when a citizen sends a report?**
The server checks the photo, runs the AI, chooses the category, works out the
severity, looks for duplicates and saves everything. It answers with a tracking
ID that the citizen can use to follow the report.

**2. Why FastAPI?**
It checks the input for us, turns Python objects into JSON and writes a test
page at `/docs` by itself. And Python is also the language of the AI part.

**3. Why does the server run the AI again if the browser already has the result?**
Because we can't trust the browser. Anyone can change what it sends. The server
only believes its own result.

**4. How do you stop someone from uploading a virus or a huge file?**
We read at most 10 MB, then really open the file as a photo. The name doesn't
matter. After that we store a new JPEG that we made ourselves, never the
original file. We also refuse photos with too many pixels.

**5. How is the admin part protected?**
Every admin request needs a secret token in a header. We compare it with
`secrets.compare_digest`, which always takes the same time, so nobody can guess
the token from tiny time differences. The token is an environment variable and
is not in our code.

**6. Is one shared password good enough for a real city?**
No. A real system needs accounts, so that we know who changed what. For a demo
it is a simple solution that we can explain completely.

**7. How do you protect privacy?**
We read the GPS once and store the photo without its hidden data. We don't ask
for a name or a phone number. What is missing: faces and number plates are not
blurred. That would be a next step.

**8. What if two people send a report at the same moment?**
FastAPI handles each request in its own thread with its own database session.
Only the AI step waits its turn, because two at once could need too much memory.

## Database and SQL

**9. Which tables do you have?**
Three. `report` has one row per report. `status_history` has one row per status
change. `duplicate_candidate` connects two reports that may be the same.

**10. Why store photos in the database? People say that is bad.**
For big systems it is: a storage service would be cheaper and faster. But the
disk of our free server is wiped at every restart, and the database is not. We
shrink photos to at most 1600 pixels, and lists never load them.

**11. Why SQLite and Postgres?**
SQLite is one file and needs no setup, so it is perfect on a laptop. Postgres
runs on its own server and keeps the data when our app restarts. SQLModel lets
us use the same Python code for both.

**12. What is SQL injection, and are you safe?**
An attacker writes SQL into a text field, hoping that we run it. We never build
SQL by joining text. SQLModel sends the command and the values separately, so
a value is never executed.

**13. Show us an SQL query you use.**
`SELECT status, COUNT(*) FROM report GROUP BY status`. It makes one group per
status and counts the rows in each. The dashboard needs it.

**14. What is a transaction, and where do you use one?**
Several changes that succeed or fail together. A new report, its first history
row and its duplicate pairs are saved with one `commit()`. A crash in between
leaves nothing half-finished.

**15. How do the hotspots work?**
We round latitude and longitude to 3 decimals, which is about 100 metres, and
group by the result. The 10 biggest groups are the hotspots. It is simple. Its
weakness: a problem right on the border between two squares is split.

## Severity

**16. How do you get the severity score?**
With fixed rules, not with AI. Points for the type (pothole 30, garbage 20,
crack 15), up to 25 for the size, and extra points for a school or hospital
nearby, a main road, a reported accident, several problems in one photo, and
confirmed duplicates. It stops at 100.

**17. Why rules and not machine learning?**
We have no data that says how serious a report "really" is. And a city must be
able to explain its decisions. We can show every reason with its points.

**18. Where do these numbers come from?**
We chose them ourselves. A pothole can throw someone off a bike, so it starts
highest. With a real city we would adjust them together with road engineers.

**19. What is the weakness of the size?**
We measure how much of the photo is covered, not metres. A small hole looks big
from close up. That is why size gives at most 25 of the 100 points.

## Duplicates

**20. How do you find duplicates?**
Two clues: distance and photo. Within 50 metres, the closer the better. And we
compare the fingerprints of the photos. Distance counts 60%, the photo 40%.

**21. What is a perceptual hash?**
A 64-bit fingerprint of how a picture looks. Two similar photos get similar
fingerprints, even if one is smaller. We count the different bits (the Hamming
distance). A normal hash like SHA-256 changes completely if one pixel changes.

**22. Why don't you merge duplicates automatically?**
Because we could be wrong, and then a real problem would disappear. The
computer suggests, a person decides, and both reports stay.

**23. What is the haversine formula?**
It gives the distance between two points on a ball. The Earth is round, and one
degree of longitude gets shorter towards the poles, so school geometry on a
flat map would be wrong.

## AI: YOLO, ONNX and metrics

**24. What is YOLO, and why did you choose it?**
"You Only Look Once": one neural network looks at the photo once and gives all
boxes with class and confidence. That makes it fast. We use the small version,
YOLO26s, because our server is small too.

**25. Did you train it yourselves?**
We did fine-tuning. The model had already learned to see from a big public
dataset. We trained it further on potholes, cracks and garbage, on a free
Kaggle graphics card. That needs far fewer photos than starting from zero.
📝 _Say how many photos and epochs._

**26. What is ONNX, and why do you need it?**
A common file format for AI models. We train with PyTorch, but PyTorch is too
big for our free server with 512 MB. ONNX Runtime is small. `ml/compare.py`
checks that both give the same boxes. 📝 _Say the result._

**27. How good is your model?**
📝 _Give precision, recall and mAP50 per class from evaluation.md, and say which
class is the weakest._ Precision: of the boxes it drew, how many were right?
Recall: of the real problems, how many did it find? mAP50 combines both, and a
box counts as right if it overlaps the real one by at least 50%.

**28. How do you know the model didn't just memorise the photos?**
We divided the photos into train, val and test (70/15/15), and the test photos
were never used in training. Edited copies of one photo always stay in the same
part. Otherwise the test would contain photos the model already knows, and the
score would be too good.

**29. What if the AI is wrong or finds nothing?**
If it finds nothing, the citizen chooses the category. If its confidence is
under 50%, the report is marked "needs verification". And an admin checks the
reports before anything is repaired.

## Deployment

**30. Where does it run, and what happens with many users?**
The app runs on Render, the data is on Neon, both on free plans. The server
sleeps after 15 minutes without visitors and handles one AI photo at a time. For
a real city we would take a paid server, put photos in a storage service and
let separate workers run the AI.
