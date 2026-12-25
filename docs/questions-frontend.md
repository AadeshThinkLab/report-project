# 30 questions judges may ask (frontend)

Say the answers in your own words, and show the place in the code if you can.
If you don't know something, say so. That is much better than a guess.

## The big decisions

**1. Why no framework like React?**
Our site has seven small pages. Plain JavaScript is enough, there is nothing to
install or build, and we can explain every line. With many more pages, or a
bigger team, a framework would start to pay off.

**2. What did you miss without a framework?**
Two things: components and automatic updates. For the first we wrote `make()` and
the `build...` functions in `ui.js`. For the second we change the page ourselves
after each answer from the server.

**3. How are your files organised?**
Each page has one HTML file and one JavaScript file. Shared parts are in `ui.js`.
Only `api.js` talks to the server.

**4. Why does only one file talk to the server?**
Then the time limit, the error handling and the password header exist once. If an
address changes, we change one line.

**5. Why are there no `localhost` addresses in your code?**
We use relative addresses like `/api/v1/reports`. The browser adds the name of
the site. The same code works on a laptop and on Render.

## HTML and CSS

**6. What is semantic HTML?**
Using elements for what they mean: `<nav>`, `<main>`, `<button>`, `<table>`.
Screen readers and keyboards then work almost by themselves. A `<div>` that looks
like a button does not react to the Enter key.

**7. How did you make the site work on phones?**
Mobile first: the normal CSS is for small screens, and `@media (min-width: ...)`
adds columns on bigger ones. The menu becomes a button. We checked widths from
320 to 1280 pixels for sideways scrolling.

**8. When do you use Flexbox and when Grid?**
Flexbox for things in one row, like buttons. Grid for columns that must line up,
like the numbers on the analytics page.

**9. What are CSS variables good for?**
Each colour is written once, in `:root`. The buttons, the map markers and the
charts all read it from there.

**10. How does the severity bar move?**
JavaScript sets the final width, for example 74%. A CSS animation starts at 0 and
grows to that width. If someone has switched off animations in their system, the
bar appears at once.

## JavaScript

**11. What do `async` and `await` do?**
A request takes time. `await` pauses our function until the answer is there, but
the page stays usable. Without `await` we would get a *promise*, not the data.

**12. What is a promise?**
An object for a result that comes later. It ends in one of two ways: it is
fulfilled with a value, or rejected with an error.

**13. Why `try`, `catch` and `finally`?**
`try` holds the normal path. `catch` shows the error as a message. `finally` runs
in both cases, so the spinner always stops.

**14. What is the DOM?**
The page as a tree of objects in the browser's memory. JavaScript changes the
tree, and the browser draws the change.

**15. What is event delegation?**
One listener on the table instead of one on each row. A click bubbles up to the
table, and `closest("tr")` tells us which row it was. Rows that we add later work
too.

**16. What are ES modules?**
Files that share functions with `export` and `import`. Variables in one file don't
get in the way of other files.

## Talking to the server

**17. What happens after I click "Send report"?**
We check the fields, put everything into a `FormData` and send it with `fetch`.
The server runs the AI, saves the report and answers with JSON. We show the score
and the tracking ID.

**18. Why `FormData` and not JSON for the photo?**
JSON can only hold text. A photo as text would be about a third bigger. `FormData`
sends the file as it is.

**19. Why don't you set the `Content-Type` header for it?**
The browser must do that. It adds a *boundary*, a text that separates the fields.
If we set the header ourselves, the boundary is missing and the server can't read
the form.

**20. How do you handle errors?**
The server always sends `{"detail": "..."}`. `api.js` turns it into an `ApiError`
with a message and a status code. Each page catches it and shows a toast. The form
keeps its content, so the user can try again.

**21. What if the server doesn't answer?**
After 30 seconds an `AbortController` stops the request, and we show a message. If
the server is asleep, a banner says that it is waking up.

**22. You check the form in the browser. Why does the server check again?**
Our check is only for comfort: quick and friendly messages. Anyone can go around
it and send a request by hand. The server's check is the one that protects us.

## Security

**23. What is XSS, and how do you stop it?**
Someone writes a script into a text field, hoping that it runs in the browser of
other visitors. We put all text in with `textContent`, so it is shown as letters
and never runs. We don't use `innerHTML` anywhere.

**24. Where is the admin password stored?**
In `sessionStorage`: only in this browser tab, and gone when it closes. It is sent
as a header with each admin request. If the server answers 401, we delete it and
show the login again.

**25. Can't I just make the hidden admin page visible?**
Yes, with the developer tools. But you see nothing secret: the list of reports is
public anyway. Changing a status or a duplicate needs the password, and the server
checks it each time.

**26. What is the `integrity` text next to the CDN links?**
A fingerprint of the file. If somebody changes the library on the CDN, the
fingerprint no longer fits and the browser refuses to run it.

## Accessibility

**27. What did you do for people with disabilities?**
Every field has a label, every photo has a text, and everything works with the
keyboard. Screen readers read out new messages. Colour is never the only sign:
badges have words, and map markers have letters.

**28. How does a blind person use the map?**
The map itself is hard to use. So the place can also be typed as two numbers, and
all charts have a table. An address search would be better. We don't have one yet.

## Map and charts

**29. How does the map work?**
Leaflet loads small square pictures, called tiles, from OpenStreetMap, and we put
markers on top. Markers that are close together become one circle with a number.
OpenStreetMap is free, but its licence says we must show its name.

**30. Why these three charts?**
Bars compare the categories. The ring shows the shares of the priorities. The line
shows how the number changes over time. The numbers are counted by the server in
SQL and Python; Chart.js only draws them.
