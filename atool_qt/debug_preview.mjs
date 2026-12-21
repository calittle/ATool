import { writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [cli, ...args] = process.argv.slice(2);
const output = path.parse(args[args.indexOf('--output') + 1]);

function saveBody(label, extension, body) {
  const filename = path.join(output.dir, `${output.name}.comms-${label}.${extension}`);
  writeFileSync(filename, body, { mode: 0o600 });
  console.log(`Saved Comms DEBUG ${label} to ${filename}`);
}

// Use the same Axios instance as the CLI's ESM preview module.
const axiosPackage = createRequire(cli).resolve('axios/package.json');
const { default: axios } = await import(pathToFileURL(path.join(path.dirname(axiosPackage), 'index.js')));

axios.interceptors.request.use(config => {
  const assembly = config.data?.CommunicationAssemblyInfo;
  if (assembly?.AssemblyRenderType === 'JSON') {
    assembly.AssemblyRenderType = 'DEBUG';
    config.atoolDebugPreview = true;
    saveBody('request', 'json', JSON.stringify(config.data, null, 2) + '\n');
  }
  return config;
});

function saveResponse(response) {
  // Axios has serialized the request body by this point. Use a flag to
  // distinguish the assembly response from any session refresh requests.
  if (!response?.config.atoolDebugPreview) return;
  const body = Buffer.from(response.data ?? '');
  let extension = 'json';
  try {
    JSON.parse(body.toString('utf8'));
  } catch {
    extension = 'txt';
  }
  const label = response.status >= 400 ? `response.${response.status}` : 'response';
  saveBody(label, extension, body);
}

axios.interceptors.response.use(response => {
  saveResponse(response);
  return response;
}, error => {
  saveResponse(error.response);
  throw error;
});

// The CLI recognizes JSON for validation and output decoding. The interceptor
// sets DEBUG on the assembly request before it goes to Comms.
args[args.lastIndexOf('--render-type') + 1] = 'JSON';
process.argv = [process.execPath, cli, ...args];
await import(pathToFileURL(cli));
