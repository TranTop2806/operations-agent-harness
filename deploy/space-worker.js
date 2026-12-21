const runtime = (async () => {
  const indexURL = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
  importScripts(indexURL + 'pyodide.js');
  const python = await loadPyodide({indexURL});
  const response = await fetch('agent.zip');
  if (!response.ok) throw new Error('Could not load the agent bundle.');
  python.unpackArchive(await response.arrayBuffer(), 'zip');
  await python.loadPackage('sqlite3');
  python.runPython('from browser_harness import dispatch');
  return python;
})();

self.onmessage = async ({data}) => {
  try {
    const python = await runtime;
    python.globals.set('demo_path', data.path);
    python.globals.set('demo_body', JSON.stringify(data.body));
    const result = JSON.parse(python.runPython('dispatch(demo_path, demo_body)'));
    self.postMessage({id: data.id, result});
  } catch (error) {
    console.error(error);
    self.postMessage({id: data.id, error: 'The offline demo could not finish this request. Refresh and try again.'});
  }
};
