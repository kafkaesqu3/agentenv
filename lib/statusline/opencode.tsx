/** @jsxImportSource @opentui/solid */
import os from 'node:os';
import path from 'node:path';
import { Plugin } from '@opencode/plugin/tui';
import type { Context } from '@opencode/plugin/tui/context';
import { createMemo, createSignal, Show } from 'solid-js';
import { contextLabel, costLabel, fitStatusLine, identityFields, statusWidth } from './statusline-format.mjs';

function contextTokens(tokens?: { input: number; output: number; reasoning: number; cache: { read: number; write: number } }) {
  return tokens ? tokens.input + tokens.output + tokens.reasoning + tokens.cache.read + tokens.cache.write : 0;
}

function sessionStatus(context: Context, sessionID: string) {
  const session = context.data.session.get(sessionID);
  const location = session?.location ?? context.location;
  const project = session && context.data.project.get(session.projectID);
  const directory = location?.directory;
  const models = context.data.location.model.list(location);
  const selected = context.ui.model.current();
  const model = models?.find(item => item.providerID === selected?.providerID && item.id === selected?.modelID);
  const provider = context.data.location.provider.list(location)?.find(item => item.id === selected?.providerID);
  const branch = location && context.data.location.vcs.info(location)?.branch.current;

  const identity = identityFields({
    host: os.hostname(),
    project: project?.name || path.basename(project?.canonical ?? '') || path.basename(directory ?? ''),
    branch,
    provider: provider?.name ?? selected?.providerID,
    model: model?.name ?? selected?.modelID,
    effort: selected ? selected.variant ?? 'default' : undefined,
  });

  const boundary = session?.revert?.messageID;
  const last = context.data.session.message.list(sessionID).findLast(
    item => item.type === 'assistant' && (!boundary || item.id < boundary) && contextTokens(item.tokens) > 0,
  );
  const capacity = last && models?.find(item => item.providerID === last.model.providerID && item.id === last.model.id)?.limit.context;
  const used = capacity ? Math.round(contextTokens(last?.tokens) / capacity * 100) : undefined;
  const cost = context.data.session.cost(sessionID);
  const metrics = [contextLabel(used, used === undefined ? undefined : Math.max(0, 100 - used)), cost > 0 ? costLabel(cost) : ''];
  return { identity, metrics };
}

function StatusLine(props: { context: Context; sessionID: string }) {
  const [width, setWidth] = createSignal(Math.max(1, props.context.renderer.width - 2));
  const status = createMemo(() => sessionStatus(props.context, props.sessionID));
  const singleLine = createMemo(() => [...status().identity, ...status().metrics].filter(Boolean).join(' | '));
  const fits = createMemo(() => statusWidth(singleLine()) <= width());
  return (
    <box width="100%" flexDirection="column" paddingLeft={1} paddingRight={1} onSizeChange={function () {
      const available = Math.max(1, this.width - 2);
      queueMicrotask(() => setWidth(available));
    }}>
      <Show when={fits()} fallback={<>
        <text fg={props.context.theme.text.muted} wrapMode="none">{fitStatusLine(status().identity, [], width())}</text>
        <text fg={props.context.theme.text.muted} wrapMode="none">{fitStatusLine(status().metrics, [], width())}</text>
      </>}>
        <text fg={props.context.theme.text.muted} wrapMode="none">{singleLine()}</text>
      </Show>
    </box>
  );
}

export default Plugin.define({
  id: 'agentenv.statusline',
  setup(context) {
    return context.ui.slot({
      append: 'session.composer.top',
      render: props => <StatusLine context={context} sessionID={props.sessionID} />,
    });
  },
});
