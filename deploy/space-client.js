const worker = new Worker('./space-worker.js');
const requests = new Map();
let nextId = 0;
let unavailable = false;

worker.addEventListener('message', ({data}) => {
  const request = requests.get(data.id);
  if (!request) return;
  clearTimeout(request.timer);
  requests.delete(data.id);
  if (data.error) request.reject(new Error(data.error));
  else request.resolve(data.result);
});

worker.addEventListener('error', () => {
  unavailable = true;
  for (const request of requests.values()) {
    clearTimeout(request.timer);
    request.reject(new Error('The demo could not load. Refresh and try again.'));
  }
  requests.clear();
});

window.runBrowserDemo = (path, body) => new Promise((resolve, reject) => {
  if (unavailable) {
    reject(new Error('The demo could not load. Refresh and try again.'));
    return;
  }
  const id = ++nextId;
  const timer = setTimeout(() => {
    requests.delete(id);
    reject(new Error('The browser demo timed out. Refresh and try again.'));
  }, 45000);
  requests.set(id, {resolve, reject, timer});
  worker.postMessage({id, path, body});
});
