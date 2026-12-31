# Ground floor

The factory from above. Each stage of the work is a room, and the rooms lie along a hall in the order of the work, with their number. The
projects of all labs that work through these stages stand together in one room. Each has a small plate in the colour of its lab, with the
name of the lab beside the code. On the wall above each hall hang the signs of the labs that work in it, and in a room the projects of one lab
stand together. The first plate says what kind of
lab works there, because all labs of one kind go through the same stages. With the pointer on a sign only the projects of that lab stay.

**What it answers:** where does the work of all labs pile up? In House each lab has a storey of its own. Here the labs are mixed and the
stages are kept apart, so a crowded stage is a crowded room.

**Reading it.** The number at the upper right of a room counts its projects. A dark room is empty. What waits for you has the signal colour,
and its room has a door to the hall. On the start page a line leads from the question to that door.

**How it grows.** `plan.ts` puts the rooms in one row above the hall, or in two rows with the hall between them, whichever is lower. A room gets
places side by side where that makes its row lower. The facts go one after the other (`MODES`). In a full factory a project is a small box with
its code and the number of its lab, and the signs show these numbers. So no lab is told apart by its colour alone.

**On a phone** one room stands below the other, and empty rooms are named in one line.

**Weak:** the size of a room follows the number of projects only roughly, because the name and the words need their place.
