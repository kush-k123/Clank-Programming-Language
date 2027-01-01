// Runs clank.py and remake.py in the browser with Pyodide
const GLUE = `
from clank import translate
from remake import remake

def convert(source, direction):
    try:
        if direction == "run":
            return translate(source)[1]
        return remake(source)[1]
    except SystemExit as problem:
        return str(problem)
    except Exception:
        return "Clank couldn't read that. Check that you picked the right button."
`;

async function start() {
  const status = document.getElementById("status");
  const buttons = document.querySelectorAll(".run");
  try {
    const python = await loadPyodide();
    await python.loadPackage("micropip");
    await python.pyimport("micropip").install(["lark", "javalang"]);
    for (const name of ["clank.py", "remake.py"]) {
      const reply = await fetch(name);
      if (!reply.ok) throw new Error(name + " is missing");
      python.FS.writeFile(name, await reply.text());
    }
    python.runPython("import sys; sys.path.insert(0, '.')");
    python.runPython(GLUE);
    const convert = python.globals.get("convert");
    for (const button of buttons) {
      button.disabled = false;
      button.onclick = () => {
        const source = document.getElementById("input").value;
        document.getElementById("output").textContent = convert(source, button.dataset.direction);
      };
    }
    status.textContent = "Ready";
  } catch (error) {
    status.textContent = "The translator didn't load. Refresh the page to try again.";
    console.error(error);
  }
}
start();
