"""Manager toolbar behavior and context-sensitive control states."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog
from .data_queries import DataQueries
from .package_documents import document_item_name


class ManagerControlActions:
    def install_manager_controls(self):
        self.field_usage_action = self.action('Find Field Usage', self.find_field_usage)
        self.fields.authoring_toolbar.addAction(self.field_usage_action)
        toolbar = self.documents.authoring_toolbar
        self.document_view_action = self.action('Hierarchy View', self.toggle_document_view)
        self.document_model_action = self.action('Model', lambda: self.document_model(open_after=True,
            regenerate=bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)))
        self.document_styles_action = self.action('Styles…', self.edit_document_styles)
        self.layout_styles_action = self.action('Styles…', self.edit_layout_styles)
        self.layouts.authoring_toolbar.addAction(self.layout_styles_action)
        self.document_model_action.setToolTip('Open the selected document model. Shift-click to regenerate first.')
        self.document_map_action = self.action('Map', self.toggle_mapping)
        self.document_map_action.setToolTip('Map a data file or clear the current map. Shift-click to remap.')
        toolbar.addActions([self.document_view_action, self.document_model_action, self.document_styles_action, self.resolve_action, self.document_map_action])
        # Keep descriptive action names for shortcuts and state handling; buttons
        # use the same compact labels as the original managers.
        labels = {
            'documents': {'Add': '➕ 📄', 'Remove': '➖ 📄', 'Hierarchy View': '📋', 'Flat View': '📋', 'Resolve…': 'Resolve'},
            'fields': {'Add': 'Add Field', 'Remove': 'Remove Field'},
            'layouts': {'Add Layout': '➕ 🧩', 'Add Content': '➕ 📝', 'Up': '⬆️', 'Down': '⬇️',
                        'Add Iteration': '➕ 🔁', 'Add Field': '➕ 🏷️', 'Remove': '➖'},
        }
        for key, mapping in labels.items():
            for action in getattr(self, key).authoring_toolbar.actions():
                if action.text() in mapping:
                    action.setToolTip(action.toolTip() or action.text())
                    action.setIconText(mapping[action.text()])
        self.documents.authoring_toolbar.reorder(['Hierarchy View', 'Model', 'Styles…', 'Resolve…', 'Map', 'Add', 'Remove', 'Apply'])
        self.layouts.authoring_toolbar.reorder(['Add Layout', 'Add Content', 'Up', 'Down', 'Add Iteration', 'Add Field', 'Styles…', 'Remove', 'Copy', 'Paste', 'Apply', 'Browse Path', 'Evaluate Condition'])
        self.fields.authoring_toolbar.reorder(['Add', 'Remove', 'Copy', 'Paste', 'Apply', 'Browse Path', 'Find Field Usage'])
        for action in self.clauses.authoring_toolbar.actions():
            if action.text() in {'Find Usage', 'Find Raw', 'Update Triggers'}:
                action.setIconText(action.text() + '...')
        self.document_view_action.setToolTip('Switch between hierarchy and flat document views.')
        for panel in (self.documents, self.fields):
            panel.selected.connect(self.update_manager_controls)
        self.layouts.tree.currentItemChanged.connect(self.update_manager_controls)
        self.layouts.tree.itemSelectionChanged.connect(self.update_manager_controls)
        self.clauses.tree.currentItemChanged.connect(self.update_manager_controls)
        self.clauses.clause_picker.currentTextChanged.connect(self.update_manager_controls)

    def edit_document_styles(self, *, choose_document=False):
        from .document_styles import DocumentStylesDialog

        if self.package_busy():
            return
        document_name = ''
        if choose_document:
            tree = self.documents.tree
            selected = tree.selectedItems()
            current = tree.currentItem()
            item = current if current in selected else next(iter(selected), None)
            prompt = QInputDialog(self)
            prompt.setWindowTitle('Edit Document Styles')
            prompt.setLabelText('Document short name or UUID')
            prompt.setTextValue(document_item_name(item) if item is not None else '')
            prompt.setMinimumWidth(400)
            accepted = prompt.exec() == QDialog.DialogCode.Accepted
            document = prompt.textValue()
            prompt.deleteLater()
            if not accepted:
                return
        else:
            record = self.selected_record('documents') or {}
            association = record.get('association') or {}
            document_name = association.get('documentShortName') or record.get('name', '')
            document = association.get('documentConfigUuid') or document_name
        if document.strip():
            dialog = DocumentStylesDialog(self, document.strip(), document_name=document_name)
            dialog.exec()
            dialog.deleteLater()

    def find_field_usage(self):
        from .field_usage import FieldUsageDialog
        selected = self.selected_fields()
        dialog = FieldUsageDialog(self, selected[0]['name'] if len(selected) == 1 else '')
        self.field_usage_dialogs = [item for item in getattr(self, 'field_usage_dialogs', []) if item.isVisible()]
        self.field_usage_dialogs.append(dialog)
        dialog.show()

    def edit_layout_styles(self):
        from .document_styles import DocumentStylesDialog

        item, node = self.layout_selection()
        if self.package_busy() or not self.layout_styles_action.isEnabled() or not node:
            return
        kind = node['kind']
        source = node['source']
        name = str(source.get('$$Id') or source.get('Name') or source.get('Id') or '').strip()
        cache = node.get('cache_source', {})
        relation = cache.get('Relationship', {})
        if kind == 'Layout':
            uuid = (cache.get('Uuid') or cache.get('Resource', {}).get('CommunicationLayoutConfigRec', {}).get('CommunicationLayoutConfigUuid')
                    or relation.get('RelCommunicationLayoutConfigUuid') or relation.get('CommunicationLayoutConfigUuid'))
        else:
            uuid = relation.get('CommunicationContentConfigUuid')
        version = cache.get('Version', {}).get('CommunicationContentVersionConfigInfo', {}).get('ShortName', '')
        if uuid or name:
            parent = item.parent() if kind == 'Content' else None
            parent_layout = ''
            while parent is not None:
                parent_node = parent.data(0, Qt.ItemDataRole.UserRole)
                if parent_node['kind'] == 'Layout':
                    parent_source = parent_node['source']
                    parent_layout = (parent_node.get('cache_source', {}).get('Uuid')
                                     or parent_source.get('$$Id') or parent_source.get('Name') or parent_source.get('Id') or '')
                    break
                parent = parent.parent()
            document = (self.layouts.document_record or {}) if kind == 'Content' else {}
            association = document.get('association') or {}
            parent_document = (association.get('documentConfigUuid') or association.get('documentShortName')
                               or document.get('name', ''))
            effective_date = self.layouts.cache_date.date().toString('yyyy-MM-dd') if parent_document else ''
            dialog = DocumentStylesDialog(self, uuid or name, document_name=name, resource_kind=kind,
                                          preferred_version=version, parent_layout=parent_layout,
                                          parent_document=parent_document, effective_date=effective_date)
            dialog.exec()
            dialog.deleteLater()

    def toggle_document_view(self):
        self.documents.set_hierarchy(not self.documents.hierarchy)
        self.settings.setValue('documentHierarchy', self.documents.hierarchy)
        self.update_manager_controls()

    def toggle_mapping(self):
        if self.package_busy() or not self.session:
            return
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.remap_data()
        elif self.session.mapped:
            self.session.mapped = False
            self.session.data = None
            self.session.data_name = 'No data mapped'
            self.session.mapping_revision += 1
            self.editor.rebuild()
            self.set_session(self.session, preserve_selection=True)
        else:
            self.choose_data()

    def update_manager_controls(self, *_):
        if not hasattr(self, 'document_view_action'):
            return
        available = bool(self.session) and not self.package_busy()
        self.field_copy_action.setEnabled(available and bool(self.selected_fields()))
        self.field_paste_action.setEnabled(available and bool(self.field_clipboard_sources()))
        document = self.selected_record('documents')
        document_editable = available and bool(document and document.get('in_at', True))
        trigger_editable = document_editable or (available and bool(document and document.get('associated')
            and str(document.get('association', {}).get('documentShortName') or '').strip()))
        self.document_view_action.setText('Flat View' if self.documents.hierarchy else 'Hierarchy View')
        self.document_view_action.setIconText('📋')
        self.document_view_action.setEnabled(available)
        self.document_model_action.setEnabled(document_editable)
        self.document_styles_action.setEnabled(available and bool(document))
        self.trigger_clause_action.setEnabled(trigger_editable)
        self.document_map_action.setText('Clear Map' if self.session and self.session.mapped else 'Map')
        self.document_map_action.setEnabled(available)
        for kind in ('documents', 'fields'):
            panel = getattr(self, kind)
            record = self.selected_record(kind)
            selected = available and bool(record and record.get('in_at', True))
            for widget in (panel.name, panel.description):
                widget.setReadOnly(not selected)
            if kind == 'fields':
                panel.expression.setReadOnly(not selected)
                panel.required.setEnabled(selected)
            for action in panel.authoring_toolbar.actions():
                if action.text() in {'Remove', 'Apply', 'Browse Path'}:
                    action.setEnabled(selected)
        item, node = self.layout_selection()
        self.layout_styles_action.setEnabled(bool(
            available and node and node['kind'] in ('Layout', 'Content')
            and self.layouts.tree.selectedItems() == [item]
        ))
        selected = document_editable and bool(node) and not node.get('readonly')
        ancestors = {kind: self.layout_ancestor(kind) for kind in ('Layout', 'Content', 'Iteration')}
        owner_key = ancestors['Content'] or ancestors['Layout']
        content = self.editor.layout_source(document, owner_key)[0] if document_editable and owner_key else None
        accepts_iteration = bool(content is not None and not isinstance(content.get('Iteration', content.get('iteration')), dict))
        path = str(node['source'].get('Path') or '') if node else ''
        valid_path = DataQueries()._validate_field_path(path, require_concat=False)[0] if path else False
        nodes = [item.data(0, Qt.ItemDataRole.UserRole) for item in self.layouts.tree.selectedItems() if not item.isHidden()]
        copy_kinds = {node['kind'] for node in nodes}
        copyable = bool(nodes) and not any(node.get('readonly') for node in nodes) and len(copy_kinds) == 1 and (copy_kinds != {'Iteration'} or len(nodes) == 1)
        up = down = False
        if selected:
            try:
                _, siblings, index = self.editor.layout_source(document, node['key'])
            except (KeyError, IndexError, TypeError):
                # Selection signals can fire between a mutation and tree rebuild.
                siblings, index = None, 0
            if isinstance(siblings, list):
                up, down = index > 0, index < len(siblings) - 1
        states = {'Add Layout': document_editable, 'Add Content': document_editable and bool(ancestors['Layout']),
                  'Add Iteration': document_editable and accepts_iteration, 'Add Field': document_editable and bool(ancestors['Iteration']),
                  'Remove': selected, 'Apply': selected, 'Up': up, 'Down': down,
                  'Copy': selected and copyable, 'Paste': document_editable and not (node and node.get('readonly')) and self.can_paste_layout(),
                  'Browse Path': selected and valid_path,
                  'Evaluate Condition': selected and bool(str(node['source'].get('Condition') or '').strip()) if node else False}
        for action in self.layouts.authoring_toolbar.actions():
            if action.text() in states:
                action.setEnabled(states[action.text()])
        clause = self.selected_clause()
        for widget in (self.clauses.name, self.clauses.description, self.clauses.expression):
            widget.setReadOnly(not (available and bool(clause)))
        for action in self.clauses.authoring_toolbar.actions():
            if action.text() in {'Save', 'Delete', 'Find Usage'}:
                action.setEnabled(available and bool(clause))
            elif action.text() == 'Insert Name':
                action.setEnabled(available and bool(self.clauses.clause_picker.currentText()))
            elif action.text() == 'Apply Composed':
                layout_target = not self.clauses.target_label.text().startswith('Target: Document')
                action.setEnabled((document_editable and bool(node) and not node.get('readonly'))
                                  if layout_target else trigger_editable)

    def can_paste_layout(self):
        """Check destination eligibility without modifying the editor or its history."""
        kind = self.layout_clipboard_kind
        if not self.layout_clipboard or kind not in {'Layout', 'Content', 'Iteration', 'Field'}:
            return False
        _, node = self.layout_selection()
        if node and node.get('readonly'):
            return False
        if kind == 'Layout':
            return True
        parent = self.layouts.tree.currentItem()
        wanted = {'Content': {'Layout'}, 'Iteration': {'Content', 'Layout'}, 'Field': {'Iteration'}}[kind]
        while parent is not None:
            node = parent.data(0, Qt.ItemDataRole.UserRole)
            if node['kind'] in wanted:
                if kind != 'Iteration':
                    return True
                source = node['source']
                return (len(self.layout_clipboard) == 1
                        and not isinstance(source.get('Iteration', source.get('iteration')), dict)
                        and (node['kind'] != 'Layout' or self.layout_clipboard[0].get('Type') == 'Spliterator'))
            parent = parent.parent()
        return False
