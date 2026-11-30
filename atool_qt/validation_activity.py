"""Keep validation detail in Activity and a compact indicator in the status bar."""
import copy
from atool_core.jsonpath_recommendations import audit_selector_paths
from .validation import PayloadValidation
from .validation_context import validation_context


class ValidationActivity:
    def selector_checks_enabled(self):
        return self.comms.settings.get('check_jsonpath_selectors', True) is True

    def show_validation_activity(self):
        # Replay on request so the indicator remains useful after Clear Activity.
        for source, messages in self.validation_messages.items():
            self.log_validation_messages(source, messages)
        self.show_panel('activity')

    def log_validation_messages(self, source, messages):
        label, expression = self.validation_details[source]
        lines = [f'Validation · {label}']
        if expression:
            lines.append(f'  Expression: {expression}')
        lines.extend(f'  - {message}' for message in messages)
        self.log('\n'.join(lines))

    def set_validation_messages(self, source, messages, *, expression=None):
        if not hasattr(self, 'validation_details'):
            self.validation_details = {}
        messages = tuple(dict.fromkeys(messages))
        previous = self.validation_messages.get(source, ())
        label, authored = validation_context(self.session, source)
        details = (label, authored if expression is None else expression)
        changed_context = self.validation_details.get(source) != details
        if messages:
            self.validation_messages[source] = messages
            self.validation_details[source] = details
        else:
            self.validation_messages.pop(source, None)
            self.validation_details.pop(source, None)
        new_messages = messages if changed_context else tuple(message for message in messages if message not in previous)
        if new_messages:
            self.log_validation_messages(source, new_messages)
        self.validation_indicator.setVisible(bool(self.validation_messages))

    def refresh_validation_messages(self):
        session = self.session
        if session is not self.validation_session:
            self.validation_messages.clear()
            self.validation_details = {}
            self.validation_session = session
        current = {}
        if session:
            payload = copy.deepcopy(session.payload)
            # Use the live clause library instead of stale embedded metadata.
            meta = payload.get('Meta')
            if isinstance(meta, dict):
                meta.pop('clause_library', None)
                meta.pop('condition_library', None)
                if isinstance(meta.get('ATool'), dict):
                    meta['ATool'].pop('clause_library', None)
            findings = []
            if self.selector_checks_enabled():
                findings.extend(audit_selector_paths(payload, session.data, mapped=session.mapped))
                findings.extend(audit_selector_paths(session.clauses, session.data,
                                                     mapped=session.mapped, path='$.clause_library'))
            for finding in findings:
                current.setdefault(finding['path'], []).extend(finding['issues'])
            check_length = self.comms.settings.get('check_jsonpath_length', False) is True
            for issue in PayloadValidation._payload_condition_validation_issues(
                    payload, check_length_paths=check_length):
                source, _, message = issue.partition(': ')
                current.setdefault(source, []).append(message)
        for source in dict.fromkeys([*current, *self.validation_messages]):
            self.set_validation_messages(source, current.get(source, ()))

    def panel_validation_changed(self, source, messages):
        # Forms emit changes while being populated; the package scan handles
        # those in one pass after the session and mapped data are in place.
        if not self.refreshing:
            if isinstance(messages, dict):
                self.set_validation_messages(source, messages['messages'], expression=messages['expression'])
            else:
                self.set_validation_messages(source, messages)
