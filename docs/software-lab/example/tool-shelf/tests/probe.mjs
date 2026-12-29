// The smoke probe: the runner starts the real service, then runs this file against it.
const base = `http://127.0.0.1:${process.argv[2]}`;
const lend = () => fetch(`${base}/loans`, { method: "POST", body: JSON.stringify({ tool: "drill", borrower: "Kim" }) });
const codes = [(await lend()).status, (await lend()).status];
console.log("first loan", codes[0], "second loan", codes[1]);
process.exit(codes[0] === 201 && codes[1] === 409 ? 0 : 1);
