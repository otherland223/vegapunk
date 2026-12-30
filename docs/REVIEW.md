# Review

An error happens once. When somebody finds one, it is repaired in three steps:

1. A test that fails because of it. When no program can see it, a line in the list below.
2. The repair, in every place that has the same error.
3. The next review goes through the list.

## Before a change to the look is shown
1. Make pictures of every page that changed: dark and light, a wide window and a phone, full and empty. Look at each one.
2. Three reviewers who did not make it look at the pictures alone: comfort for long reading, order of importance, and a first-time reader with tired eyes. They do not hear what the maker or the owner thinks.
3. Go through the errors below.
4. The same error can stand in four places: pages, views, figures and the site. Look at all of them.

| Error that was made | What finds it now |
|---|---|
| White walls and bars shone in dark, brighter than the text | `cp/test/look.test.ts` |
| The core was one large white area in the dark figures, and a repair took the signal colour from a sign | `cp/test/look.test.ts` |
| The card for shared links (`assets/og.png`) kept the old look | step 4: it is a photo of the first screen of the website, made anew when that changes |
| The figures and the site had other colours than the pages | `cp/test/look.test.ts` |
| The site kept an old first picture after the README had a new one, and its figures had a system font | `cp/test/look.test.ts` |
| Text ran out of its box or touched a line | `cp/test/views.test.ts` |
| Previews of views were empty | step 1: open `/views` without scrolling |
| One could not see at which stage a project stands | step 2: ask "how far is each project?" |
| The examples did not fit what a lab does | step 2: ask "what does this lab do?" |
| A cut name read like another one, or a picture was cut badly | step 1: read every word in the picture |
