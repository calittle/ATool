import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { Worker } from 'node:worker_threads';

const [cli, htmlPath, ...args] = process.argv.slice(2);
const sessionOption = args[1] === '--session' ? args[2] : undefined;
const timeoutIndex = args.lastIndexOf('--timeout');
const timeout = timeoutIndex === -1 ? undefined : args[timeoutIndex + 1];
const writeResult = result => process.stdout.write(JSON.stringify(result) + '\n');

async function saveMetadata(sessionKey) {
  const saveArgs = args.slice(sessionOption === undefined ? 1 : 3);
  // Keep the metadata command in this process so cancelling the save also stops it.
  const worker = new Worker(cli, {
    argv: ['content', '--session', sessionKey, ...saveArgs],
    stdout: true,
    stderr: true,
  });
  worker.stderr.pipe(process.stderr, { end: false });
  let stdout = '';
  worker.stdout.setEncoding('utf8');
  worker.stdout.on('data', chunk => { stdout += chunk; });
  const exitCode = await new Promise((resolve, reject) => {
    worker.once('exit', resolve);
    worker.once('error', reject);
  });
  try {
    const result = JSON.parse(stdout);
    if (exitCode === 0 || result?.ok === false) return result;
  } catch {
    // The CLI normally returns structured JSON, including on request failure.
  }
  throw new Error('OCCS CLI did not return a valid Content metadata save result.');
}

async function saveContent() {
  const lib = pathToFileURL(path.join(path.dirname(cli), '..', 'lib') + path.sep);
  const [{ loadSession }, { mutateJson }, html] = await Promise.all([
    import(new URL('session.js', lib)),
    import(new URL('api.js', lib)),
    readFile(htmlPath),
  ]);
  // Resolve the alias before saving so both writes target the same environment.
  const { sessionKey } = loadSession({ sessionName: sessionOption });
  const result = await saveMetadata(sessionKey);
  if (result?.ok === false) {
    writeResult(result);
    process.exitCode = 1;
    return;
  }
  const version = result?.versionUuid;
  const config = result?.configId?.resolved;
  if (result?.ok !== true || !version || !config) {
    throw new Error('OCCS CLI did not return the saved Content version and Config ID.');
  }

  // Pick up any credentials or cookies refreshed by the CLI metadata save.
  const session = loadSession({ sessionName: sessionKey });
  const resource = '/api/CommunicationContent/v1/CommunicationContentVersionConfigRec/'
    + encodeURIComponent(version) + '/CommunicationContentVersionConfigInfo/CommunicationContentVersionConfigData/1/ContentData';
  await mutateJson(session, 'PUT', resource, {
    ContentType: 'multipart',
    FileName: 'textName',
    FileContent: html.toString('base64'),
  }, { headers: { transactionconfigid: String(config) }, timeout });
  writeResult(result);
}

try {
  await saveContent();
} catch (error) {
  // The upload error can include the whole request. Report status without its body.
  const status = error?.response?.status;
  const message = error.code === 'OCCS_SSO_EXPIRED'
    ? error.message
    : Number.isInteger(status)
      ? `Comms rejected the Content HTML upload (HTTP status code ${status}).`
      : error.message;
  writeResult({ ok: false, error: { message } });
  process.exitCode = 1;
}
