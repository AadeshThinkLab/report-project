# Manual test: 15 steps

Do this before the demo, and after every bigger change. Do it once on a laptop
and once on a phone.

**Prepare**

1. Start the server: `uvicorn backend.main:app --reload`
2. Add demo reports: `python scripts/seed.py --lat 30.901 --lon 75.857`
3. Have ready: a street photo (JPEG), a PDF or GIF file, and your admin password
   (`ADMIN_TOKEN` in `.env`).
4. Open <http://127.0.0.1:8000/> and the developer tools (F12 → *Console*).

> **Is the AI trained yet?** Without `models/best.onnx` the AI never finds
> anything. Then you always see the second result in step 4.

| # | Do this | You should see | OK? |
|---|---|---|---|
| 1 | Open the start page. | Header, three steps and the form. "Report" is highlighted in the menu. No red text in the console. | |
| 2 | Click **Send report** without filling in anything. | A red message under the photo and one under the place. Nothing was sent (*Network* tab). | |
| 3 | Choose the PDF or GIF file. | "This file type does not work. Please use JPEG, PNG or WebP." | |
| 4 | Choose the street photo and click **Analyse photo**. | A spinner, then **either** your photo and the photo with boxes side by side and a table, **or** "The AI found no problem" and a list to choose the category. | |
| 5 | Click on the map. Then click on another place. | A marker appears and moves. Latitude and longitude change. | |
| 6 | Write a description with `<b>test</b>` in it, tick "main road" and click **Send report**. | "Thank you", a tracking ID like CL-7F3K9Q, the score with a growing bar, and "Main road +10" in the table. | |
| 7 | Write down the ID. Click **Report another problem** and send the same photo at the same place (type the same two numbers). | A warning: "Someone may have reported this already", with a link to the first report. | |
| 8 | Open **Track**, type the ID in small letters and press Enter. | Photo, details, score and history. The description shows `<b>test</b>` as text, not in bold. The time is Indian time. | |
| 9 | Change the ID in the address to `CL-ZZZZZZ`. | "We found no report with this ID." | |
| 10 | Open **Map**. Click a circle with a number, then a marker. Untick "Pothole". | It zooms in, a popup with a Track link opens, and the red P markers disappear. The text "Showing … of …" changes. | |
| 11 | Open **Admin** and log in with a wrong password, then with the right one. | First "This password is not right.", then the list of reports. | |
| 12 | Set the filter *Status* to "Submitted", then reload the page. | Only submitted reports. The filter is still set after the reload. | |
| 13 | Click a row. Choose "In progress", write a note and click **Save**. | A green message. The row and the history change. The note is also on the Track page. | |
| 14 | Open **Duplicates** and click **Confirm** on the first card. | The card disappears, and the number of pairs goes down by one. On the Track page of the older report the score is 3 points higher (unless it already had +9 or 100). | |
| 15 | Open **Analytics**. Click **View on map** in the hotspot table. Then open the start page, choose the photo, stop the server (Ctrl+C) and click **Analyse photo**. | Four numbers and three charts. The map opens at the hotspot. With the server off: "Could not reach the server", and the button works again. | |

**Also try once**

- Only the keyboard: Tab, Enter, Space and the arrow keys. You always see where
  you are.
- A phone, or the phone view of the developer tools at 375 px: nothing scrolls
  sideways.
- On Render after 20 quiet minutes: the first page load takes about a minute.

**Clean up:** `python scripts/seed.py --clear` removes the demo reports. The
reports that you sent yourself stay.

| Date | Who | Device and browser | Steps that failed |
|---|---|---|---|
| | | | |
