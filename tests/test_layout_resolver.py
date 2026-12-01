"""Portable integration checks for the cached layout resolver."""

from __future__ import annotations

import json
import html
import tempfile
import unittest
from pathlib import Path

from atool_core.layout_resolver import LayoutResolver, format_report


class LayoutResolverTests(unittest.TestCase):
    def test_optional_bare_path_match_requirement_controls_resolve(self):
        template_path = self.cache / 'packages/Pkg/versions/v1/AssemblyTemplate.json'
        template = json.loads(template_path.read_text())
        template['Documents'][0]['Condition'] = '$..customerContactDetails[?(@.contactType == "LETTER")]'
        template_path.write_text(json.dumps(template))
        self.assertFalse(LayoutResolver(self.cache, 'Pkg', 'Doc', {}).resolve('header')['document_triggered'])
        for enabled in (False, True):
            result = LayoutResolver(self.cache, 'Pkg', 'Doc', {},
                                    bare_paths_require_match=enabled).resolve('header')
            self.assertEqual(not enabled, result['document_triggered'])

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.cache = Path(self.temporary.name)

        def save(relative: str, value: object) -> None:
            path = self.cache / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value), encoding="utf-8")

        active = {"Items": [{"StatusCode": "Active", "EffDtTm": "2026-01-01T00:00:00Z"}]}
        save("packages/Pkg/versions/v1/AssemblyTemplate.json", {
            "Documents": [
                {"$$Id": "Doc", "Condition": "$[?(@.show == true)]"},
                {"$$Id": "Trigger Catalog", "Layouts": [{
                    "$$Id": "header",
                    "Contents": [{
                        "$$Id": "conditional-content",
                        "Condition": "$[?(@.includeExtra == true)]",
                    }],
                }]},
            ],
            "Fields": [
                {"Name": "Name", "Path": "$.name"},
                {"Name": "Address", "Path": "$.address"},
            ],
        })
        save("documents/Doc/Doc_master.json", {
            "CommunicationDocumentMasterVersions": [{"CommunicationDocumentVersionConfigRec": {
                "CommunicationDocumentVersionConfigInfo": {"ShortName": "1.0"}, "Status": active,
            }}],
        })
        save("documents/Doc/versions/1.0.json", {
            "CommunicationDocumentVersionLayouts": [{
                "CommunicationLayoutConfigRec": {
                    "CommunicationLayoutConfigUuid": "layout-1",
                    "CommunicationLayoutConfigInfo": {"ShortName": "header"},
                },
                "CommunicationDocumentVersionConfigCommunicationLayoutConfigRelRec": {
                    "CommunicationDocumentVersionConfigCommunicationLayoutConfigRelInfo": {
                        "LayoutRelIndex": 1, "LayoutPlacement": "Header",
                    },
                },
            }],
        })
        save("layouts/header/header.json", {
            "CommunicationLayoutConfigRec": {
                "CommunicationLayoutConfigUuid": "layout-1",
                "CommunicationLayoutConfigInfo": {"ShortName": "header", "LayoutType": "Block"},
            },
            "CommunicationLayoutLayouts": [],
            "CommunicationLayoutContents": [{
                "ShortName": "header-content",
                "CommunicationLayoutConfigCommunicationContentConfigRelRec": {
                    "CommunicationLayoutConfigCommunicationContentConfigRelInfo": {
                        "ContentRelIndex": 1, "ContentAlwaysTriggerInd": True,
                    },
                },
            }, {
                "ShortName": "conditional-content",
                "CommunicationLayoutConfigCommunicationContentConfigRelRec": {
                    "CommunicationLayoutConfigCommunicationContentConfigRelInfo": {
                        "ContentRelIndex": 2, "ContentAlwaysTriggerInd": False,
                    },
                },
            }],
        })
        for name in ("header-content", "address-content", "conditional-content"):
            save(f"contents/{name}/{name}_master.json", {
                "CommunicationContentMasterVersions": [{"CommunicationContentVersionConfigRec": {
                    "CommunicationContentVersionConfigInfo": {
                        "ShortName": "1.0",
                        "CommunicationContentVersionConfigData": {"Items": [{"ContentData": {"FileId": name}}]},
                    },
                    "Status": active,
                }}],
            })
        header_blob = (
            '<p><comms-cond>$Cond{"Condition":"Name != null","Text":"'
            '<comms-data>$Data{"Id":"Name"}<comms-transform type="substring" start="1" length="3"></comms-transform></comms-data>'
            '"}</comms-cond></p>'
            '<p><comms-cond>$Cond{"Condition":"Address empty false","Content":"address-content"}</comms-cond></p>'
            '<p><comms-cond>$Cond{"Condition":"PackagePageNum == 1","Text":"page one"}</comms-cond></p>'
            '<p><comms-cond>$Cond{"Condition":"PackagePageCount == 1","Text":"one page total"}</comms-cond></p>'
            '<p><comms-cond>$Cond{"Condition":"GRIDPAGENUMBER == 1","Text":"grid page one"}</comms-cond></p>'
            '<p><comms-cond>$Cond{"Condition":"Name not empty","Text":"name present"}</comms-cond></p>'
        )
        address_blob = '<p><comms-data>$Data{"Id":"Address"}</comms-data></p>'
        for name, blob in (
            ("header-content", header_blob),
            ("address-content", address_blob),
            ("conditional-content", "<p>extra relationship content</p>"),
        ):
            path = self.cache / f"contents/{name}/versions/1.0/{name}.blob"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(blob, encoding="utf-8")

    def test_nested_content_substring_and_default_page(self) -> None:
        result = LayoutResolver(self.cache, "Pkg", "Doc", {"show": True, "name": "ABCDE", "address": "Main St"}, effective_date="2026-09-25").resolve("header")
        report = format_report(result)
        self.assertIn("ABC\n", report)
        self.assertIn("Main St", report)
        self.assertIn("page one", report)
        self.assertIn("one page total", report)
        self.assertIn("grid page one", report)
        self.assertIn("name present", report)
        self.assertEqual([], result["warnings"])

    def test_bill_heading_conditions_with_spaces_and_nested_data_are_evaluated(self) -> None:
        template_path = self.cache / 'packages/Pkg/versions/v1/AssemblyTemplate.json'
        template = json.loads(template_path.read_text())
        field_names = ['isEnglishBill', 'has_DevAccount', 'DC2_BY_SATYPE', 'DC2_BY_RATESCHED', 'isStatement']
        template['Fields'].extend({'Name': name, 'Path': '$.'+name} for name in field_names)
        template_path.write_text(json.dumps(template))
        non_residential = 'Non-Residential Tariff (Unmetered Supply)'
        conditions = [
            ('isEnglishBill empty false && has_DevAccount empty false', 'Developer Bill'),
            (f"DC2_BY_SATYPE == '{non_residential}' || DC2_BY_RATESCHED == '{non_residential}'", 'Non-Residential Tariff'),
            (f"DC2_BY_SATYPE empty false && DC2_BY_SATYPE \u00a0!= '{non_residential}' && has_DevAccount empty true", '<comms-data>$Data{"Id":"DC2_BY_SATYPE"}</comms-data>'),
            (f"DC2_BY_RATESCHED empty false && DC2_BY_RATESCHED \u00a0!= '{non_residential}' && has_DevAccount empty true", '<comms-data>$Data{"Id":"DC2_BY_RATESCHED"}</comms-data>'),
            ('isStatement empty false', 'Group Bill'),
        ]
        markup = ''.join('<comms-cond>$Cond{"Condition":'+json.dumps(expression)+', "Text":"'+target+'"}</comms-cond>' for expression, target in conditions)
        (self.cache/'contents/header-content/versions/1.0/header-content.blob').write_text(html.escape(markup, quote=True))
        cases = [
            ({'isEnglishBill':'ENGLISH', 'has_DevAccount':'yes', 'DC2_BY_SATYPE':non_residential}, [True, True, False, False, False], ['Developer Bill', 'Non-Residential Tariff']),
            ({'DC2_BY_SATYPE':'Residential', 'DC2_BY_RATESCHED':'E-RES', 'isStatement':'yes'}, [False, False, True, True, True], ['Residential', 'E-RES', 'Group Bill']),
        ]
        for payload, expected, rendered in cases:
            with self.subTest(payload=payload):
                result = LayoutResolver(self.cache, 'Pkg', 'Doc', {'show':True, **payload}, effective_date='2026-09-25').resolve('header')
                content = result['layout']['children'][0]
                self.assertEqual([node['passed'] for node in content['children']], expected)
                self.assertFalse(any('parse a conditional' in warning for warning in result['warnings']))
                for text in rendered:
                    self.assertIn(text, content['rendered'])

    def test_conditional_content_accepts_whitespace_around_keys_and_closing_braces(self) -> None:
        markup = '<comms-cond> \n$Cond { "Condition" : "Address empty false" ,\n "Content" : "address-content" \n} \n</comms-cond>'
        (self.cache/'contents/header-content/versions/1.0/header-content.blob').write_text(markup)
        result = LayoutResolver(self.cache, 'Pkg', 'Doc', {'show':True, 'address':'Main St'}, effective_date='2026-09-25').resolve('header')
        content = result['layout']['children'][0]
        self.assertTrue(content['children'][0]['passed'])
        self.assertIn('Main St', content['rendered'])
        self.assertEqual([], result['warnings'])

    def test_selector_chain_finds_iteration_on_original_layout(self) -> None:
        template_path = self.cache/'packages/Pkg/versions/v1/AssemblyTemplate.json'
        template = json.loads(template_path.read_text())
        template['Documents'][0]['Layouts'] = [{'$$Id':'header', 'Contents':[
            {'$$Id':'address-content', 'Iteration':{'$$Id':'AddressRows', 'Path':'$.addresses[*]',
                'Fields':[{'Name':'Address', 'Path':'$.street'}]}}
        ]}]
        # A different layout using the same content must not supply its iterator.
        template['Documents'].append({'$$Id':'Other', 'Layouts':[{'$$Id':'other-layout', 'Contents':[
            {'$$Id':'address-content', 'Iteration':{'$$Id':'OtherRows', 'Path':'$.wrong[*]',
                'Fields':[{'Name':'Address', 'Path':'$.wrongStreet'}]}}
        ]}]})
        template_path.write_text(json.dumps(template))
        header = '<comms-cond>$Cond{"Condition":"Name empty false", "Text":"<comms-cond>$Cond{"Condition":"Name empty false", "Content":"conditional-content"}</comms-cond>"}</comms-cond>'
        intermediate = '<comms-cond>$Cond{"Condition":"Name empty false", "Content":"address-content"}</comms-cond>'
        address = '<comms-loop><comms-data>$Data{"Id":"AddressRows"}</comms-data></comms-loop><p><comms-data>$Data{"Id":"Address"}</comms-data></p>'
        for name, markup in [('header-content',header), ('conditional-content',intermediate), ('address-content',address)]:
            (self.cache/f'contents/{name}/versions/1.0/{name}.blob').write_text(markup)
        payload = {'show':True, 'name':'Alice', 'addresses':[{'street':'Main St'}, {'street':'Side St'}], 'wrong':[{'wrongStreet':'Wrong Street'}]}
        result = LayoutResolver(self.cache,'Pkg','Doc',payload,effective_date='2026-09-25').resolve('header')
        content = result['layout']['children'][0]
        self.assertEqual(content['rendered'], 'Main St\nSide St')
        self.assertNotIn('unresolved loop', format_report(result))
        self.assertEqual([],result['warnings'])
        def descendants(node):
            yield node
            for child in node.get('children',[]):
                yield from descendants(child)
        loops = [node for node in descendants(content) if node.get('kind')=='loop']
        self.assertEqual(loops[0]['name'],'AddressRows')
        self.assertEqual(loops[0]['count'],2)
        fields = [node for node in descendants(content) if node.get('kind')=='field']
        self.assertEqual([node['values'] for node in fields],[['Main St'],['Side St']])
        self.assertEqual([node['iteration_index'] for node in fields],[1,2])
        missing = LayoutResolver(self.cache,'Pkg','Doc',payload,effective_date='2026-09-25')._content('header-content',layout_context='unconfigured-layout')
        self.assertIn('[unresolved loop]',missing['rendered'])
        suppressed = LayoutResolver(self.cache,'Pkg','Doc',{'show':True},effective_date='2026-09-25').resolve('header')
        self.assertEqual(suppressed['layout']['children'][0]['rendered'],'')

    def test_page_override_and_suppressed_content(self) -> None:
        result = LayoutResolver(
            self.cache,
            "Pkg",
            "Doc",
            {"show": True, "name": "ABCDE"},
            effective_date="2026-09-25",
            system_fields={"PackagePageCount": 2, "PackagePageNum": 2, "GRIDPAGENUMBER": 2},
        ).resolve("header")
        content = result["layout"]["children"][0]
        self.assertEqual("ABC\nname present", content["rendered"])
        self.assertFalse(content["children"][1]["passed"])
        self.assertFalse(content["children"][2]["passed"])
        self.assertFalse(content["children"][3]["passed"])
        self.assertFalse(content["children"][4]["passed"])

    def test_document_gate_suppresses_layout(self) -> None:
        result = LayoutResolver(self.cache, "Pkg", "Doc", {"show": False}, effective_date="2026-09-25").resolve("header")
        self.assertFalse(result["document_triggered"])
        self.assertFalse(result["layout"]["passed"])

    def test_package_wide_relationship_condition_selects_content(self) -> None:
        result = LayoutResolver(
            self.cache,
            "Pkg",
            "Doc",
            {"show": True, "name": "ABCDE", "includeExtra": True},
            effective_date="2026-09-25",
        ).resolve("header")
        content = result["layout"]["children"][1]
        self.assertTrue(content["passed"])
        self.assertEqual("conditional-content", content["name"])
        self.assertEqual("extra relationship content", content["rendered"])
        self.assertTrue(content["children"][0]["passed"])
        self.assertEqual(["Trigger Catalog"], content["children"][0]["sources"])

    def test_package_wide_relationship_condition_suppresses_content(self) -> None:
        result = LayoutResolver(
            self.cache,
            "Pkg",
            "Doc",
            {"show": True, "name": "ABCDE", "includeExtra": False},
            effective_date="2026-09-25",
        ).resolve("header")
        content = result["layout"]["children"][1]
        self.assertFalse(content["passed"])
        self.assertFalse(content["children"][0]["passed"])
        self.assertNotIn("extra relationship content", format_report(result))

    def test_selected_document_condition_precedes_package_wide_conflict(self) -> None:
        template_path = self.cache / "packages/Pkg/versions/v1/AssemblyTemplate.json"
        template = json.loads(template_path.read_text(encoding="utf-8"))
        template["Documents"][0]["Layouts"] = [{
            "$$Id": "header",
            "Contents": [{
                "$$Id": "conditional-content",
                "Condition": "$[?(@.selectedRule == true)]",
            }],
        }]
        template_path.write_text(json.dumps(template), encoding="utf-8")

        result = LayoutResolver(
            self.cache,
            "Pkg",
            "Doc",
            {"show": True, "name": "ABCDE", "includeExtra": False, "selectedRule": True},
            effective_date="2026-09-25",
        ).resolve("header")
        content = result["layout"]["children"][1]
        self.assertTrue(content["passed"])
        self.assertEqual(["Doc"], content["children"][0]["sources"])

    def test_missing_relationship_condition_stays_unknown(self) -> None:
        layout_path = self.cache / "layouts/header/header.json"
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        layout["CommunicationLayoutContents"].append({
            "ShortName": "cache-only-content",
            "CommunicationLayoutConfigCommunicationContentConfigRelRec": {
                "CommunicationLayoutConfigCommunicationContentConfigRelInfo": {
                    "ContentRelIndex": 3,
                    "ContentAlwaysTriggerInd": False,
                },
            },
        })
        layout_path.write_text(json.dumps(layout), encoding="utf-8")

        result = LayoutResolver(
            self.cache,
            "Pkg",
            "Doc",
            {"show": True, "name": "ABCDE"},
            effective_date="2026-09-25",
        ).resolve("header")
        content = result["layout"]["children"][2]
        self.assertIsNone(content["passed"])
        self.assertIn("No Assembly Template content condition found", content["warning"])

    def test_triggered_image_reports_asset_without_decoding_blob(self) -> None:
        template_path = self.cache / "packages/Pkg/versions/v1/AssemblyTemplate.json"
        template = json.loads(template_path.read_text(encoding="utf-8"))
        template["Documents"][1]["Layouts"][0]["Contents"].append({
            "$$Id": "conditional-image",
            "Condition": "$[?(@.includeImage == true)]",
        })
        template_path.write_text(json.dumps(template), encoding="utf-8")

        layout_path = self.cache / "layouts/header/header.json"
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        layout["CommunicationLayoutContents"].append({
            "ShortName": "conditional-image",
            "CommunicationLayoutConfigCommunicationContentConfigRelRec": {
                "CommunicationLayoutConfigCommunicationContentConfigRelInfo": {
                    "ContentRelIndex": 3,
                    "ContentAlwaysTriggerInd": False,
                },
            },
        })
        layout_path.write_text(json.dumps(layout), encoding="utf-8")

        active = {"Items": [{"StatusCode": "Active", "EffDtTm": "2026-01-01T00:00:00Z"}]}
        master_path = self.cache / "contents/conditional-image/conditional-image_master.json"
        master_path.parent.mkdir(parents=True, exist_ok=True)
        master_path.write_text(json.dumps({
            "CommunicationContentConfigRec": {
                "CommunicationContentConfigInfo": {"ContentType": "Image"},
            },
            "CommunicationContentMasterVersions": [{"CommunicationContentVersionConfigRec": {
                "CommunicationContentVersionConfigInfo": {
                    "ShortName": "1.0",
                    "CommunicationContentVersionConfigData": {"Items": [{
                        "ContentData": {"FileId": "image-id", "FileName": "sample.png"},
                        "CommunicationContentVersionConfigImageData": {
                            "ImageFormat": "PNG", "ResolutionDPI": 300,
                        },
                    }]},
                },
                "Status": active,
            }}],
        }), encoding="utf-8")
        blob_path = self.cache / "contents/conditional-image/versions/1.0/image-id.blob"
        blob_path.parent.mkdir(parents=True, exist_ok=True)
        blob_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff")

        result = LayoutResolver(
            self.cache,
            "Pkg",
            "Doc",
            {"show": True, "name": "ABCDE", "includeImage": True},
            effective_date="2026-09-25",
        ).resolve("header")
        content = result["layout"]["children"][2]
        self.assertTrue(content["passed"])
        self.assertEqual("[image: sample.png]", content["rendered"])
        self.assertEqual("PNG", content["assets"][0]["format"])

    def test_iteration_fields_render_for_each_matching_row(self) -> None:
        template_path = self.cache / "packages/Pkg/versions/v1/AssemblyTemplate.json"
        template = json.loads(template_path.read_text(encoding="utf-8"))
        template["Documents"][0]["Layouts"] = [{
            "$$Id": "header",
            "Contents": [{
                "$$Id": "iterated-content",
                "Condition": "$[?(@.rows empty false)]",
                "Iteration": {
                    "$$Id": "Rows",
                    "Type": "Iterator",
                    "Path": "$.rows[*]",
                    "Fields": [{"Name": "RowName", "Path": "$.name"}],
                },
            }],
        }]
        template_path.write_text(json.dumps(template), encoding="utf-8")

        layout_path = self.cache / "layouts/header/header.json"
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        layout["CommunicationLayoutContents"].append({
            "ShortName": "iterated-content",
            "CommunicationLayoutConfigCommunicationContentConfigRelRec": {
                "CommunicationLayoutConfigCommunicationContentConfigRelInfo": {
                    "ContentRelIndex": 3,
                    "ContentAlwaysTriggerInd": False,
                },
            },
        })
        layout_path.write_text(json.dumps(layout), encoding="utf-8")

        active = {"Items": [{"StatusCode": "Active", "EffDtTm": "2026-01-01T00:00:00Z"}]}
        master_path = self.cache / "contents/iterated-content/iterated-content_master.json"
        master_path.parent.mkdir(parents=True, exist_ok=True)
        master_path.write_text(json.dumps({
            "CommunicationContentMasterVersions": [{"CommunicationContentVersionConfigRec": {
                "CommunicationContentVersionConfigInfo": {
                    "ShortName": "1.0",
                    "CommunicationContentVersionConfigData": {
                        "Items": [{"ContentData": {"FileId": "iterated-content"}}],
                    },
                },
                "Status": active,
            }}],
        }), encoding="utf-8")
        blob_path = self.cache / "contents/iterated-content/versions/1.0/iterated-content.blob"
        blob_path.parent.mkdir(parents=True, exist_ok=True)
        blob_path.write_text(
            '<p><comms-loop><comms-data>$Data{"Id":"Rows"}</comms-data></comms-loop>'
            '<comms-data>$Data{"Id":"RowName"}</comms-data></p>',
            encoding="utf-8",
        )

        result = LayoutResolver(
            self.cache,
            "Pkg",
            "Doc",
            {"show": True, "name": "ABCDE", "rows": [{"name": "Alpha"}, {"name": "Beta"}]},
            effective_date="2026-09-25",
        ).resolve("header")
        content = result["layout"]["children"][2]
        self.assertTrue(content["passed"])
        self.assertEqual("Alpha\nBeta", content["rendered"])
        loop = content["children"][1]
        self.assertEqual(2, loop["count"])
        self.assertEqual(["Alpha"], loop["children"][0]["children"][0]["values"])
        self.assertNotIn("Iteration context", "\n".join(result["warnings"]))

    def test_embedded_data_in_conditions_uses_current_iteration_row(self) -> None:
        template = {'Documents': [{'$$Id': 'Doc'}], 'Fields': [
            {'Name': 'isChineseBill', 'Path': '$.chinese'},
            {'Name': 'block', 'Path': '$.wrongBlock'}]}
        iteration = {'$$Id': 'Rows', 'Path': '$.rows[*]',
                     'Fields': [{'Name': 'block', 'Path': '$.block'}]}
        marker = '<comms-data>$Data{"Id":"block"}</comms-data>'
        choices = [('First', '首'), ('Next', '次'), ('Over', '逾')]
        for escaped in (False, True):
            with self.subTest(escaped=escaped):
                fragments = []
                for block, label in choices:
                    condition = f"isChineseBill empty false && '{marker}' == '{block}'"
                    body = (json.dumps({'Condition': condition, 'Text': label}, ensure_ascii=False) if escaped
                            else '{"Condition":"' + condition + '","Text":"' + label + '"}')
                    fragments.append('<comms-cond>$Cond' + body + '</comms-cond>')
                blob = self.cache / 'contents/header-content/versions/1.0/header-content.blob'
                blob.write_text(''.join(fragments))
                payload = {'chinese': True, 'wrongBlock': 'Wrong',
                           'rows': [{'block': block} for block, _ in choices]}
                resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', payload, assembly_template=template)
                content = resolver._content('header-content', iteration=iteration)
                self.assertEqual(content['rendered'], '首\n次\n逾')
                for index, row in enumerate(content['children'][0]['children']):
                    self.assertEqual([check['passed'] for check in row['children']],
                                     [index == selected for selected in range(3)])
                    field = row['children'][index]['children'][0]
                    self.assertEqual(field['values'], [choices[index][0]])
                    self.assertEqual(field['iteration_index'], index + 1)
                self.assertEqual(resolver.warnings, [])

    def test_nested_condition_and_data_inside_another_condition(self) -> None:
        resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', {'name': 'First', 'address': 'Main St'})
        embedded = ('<comms-cond>$Cond{"Condition":"Name != null","Text":"'
                    '<comms-data>$Data{"Id":"Name"}</comms-data>"}</comms-cond>')
        markup = ('<comms-cond>$Cond{"Condition":"\'' + embedded + '\' == \'First\'",'
                  '"Text":"<comms-data>$Data{"Id":"Address"}</comms-data>"}</comms-cond>')
        branches, rendered = resolver._markup(markup)
        self.assertEqual(rendered, 'Main St')
        self.assertTrue(branches[0]['passed'])
        self.assertEqual(branches[0]['children'][0]['kind'], 'condition')
        self.assertEqual(branches[0]['children'][0]['children'][0]['values'], ['First'])
        self.assertEqual(resolver.warnings, [])

    def test_embedded_values_cannot_change_condition_structure(self) -> None:
        marker = '<comms-data>$Data{"Id":"Name"}</comms-data>'
        condition = f"'{marker}' == 'First'"
        markup = '<comms-cond>$Cond{"Condition":"' + condition + '","Text":"selected"}</comms-cond>'
        for value, passed in [('First', True), ("First' || unknown == true || 'x", False),
                              ('First" && unknown == false', False), ('', False)]:
            with self.subTest(value=value):
                resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', {'name': value})
                branches, rendered = resolver._markup(markup)
                self.assertIs(branches[0]['passed'], passed)
                self.assertEqual(rendered, 'selected' if passed else '')
                self.assertEqual(resolver.warnings, [])
        unknown = markup.replace('"Id":"Name"', '"Id":"Missing"')
        resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', {})
        branches, rendered = resolver._markup(unknown)
        self.assertIsNone(branches[0]['passed'])
        self.assertEqual(rendered, '')
        self.assertIn("Unknown field 'Missing'", '\n'.join(resolver.warnings))

    def test_rich_text_runs_in_conditional_syntax(self) -> None:
        template = {'Documents': [{'$$Id': 'Doc'}], 'Fields': [
            {'Name': name, 'Path': '$.' + name}
            for name in ('isEnglishBill', 'isChineseBill', 'isBillCopySimple', 'DC350', 'DC8')
        ]}
        span = '<span style="color:rgb(29,28,29);font-size:8pt;">'
        cases = [
            ('isEnglishBill empty false && </span>' + span + 'isBillCopySimple==0', 'Text', '<p>First</p><p>copy</p>', 'First\ncopy'),
            ('isEnglishBill empty false && </span>' + span + 'isBillCopySimple>0', 'Text', 'Extra copy', ''),
            ('isChineseBill empty false && isBillCopySimple==0', 'Text', '<span class="Ming">繳賬號碼：</span>', '繳賬號碼：'),
            ('isChineseBill empty false && DC350 empty false && DC8 <= 0.0', '</span>' + span + 'Content', 'address-content', 'Main St'),
        ]
        for expression, kind, target, expected in cases:
            with self.subTest(expression=expression):
                markup = ('<comms-cond>' + span + '$Cond{"Condition":"' + expression
                          + '",</span>' + span + '"' + kind + '":"' + target
                          + '"}</span></comms-cond>')
                resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', {
                    'isEnglishBill': True, 'isChineseBill': True, 'isBillCopySimple': 0,
                    'DC350': 1, 'DC8': 0, 'address': 'Main St',
                }, assembly_template={**template, 'Fields': [*template['Fields'], {'Name': 'Address', 'Path': '$.address'}]})
                branches, rendered = resolver._markup(markup)
                self.assertIs(branches[0]['passed'], bool(expected))
                self.assertEqual(rendered.strip(), expected)
                self.assertEqual(resolver.warnings, [])

    def test_field_names_match_case_insensitively_in_conditions_and_data(self) -> None:
        resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', {'manual': 0}, assembly_template={
            'Documents': [{'$$Id': 'Doc'}],
            'Fields': [{'Name': 'isBillManual', 'Path': '$.manual'}],
        })
        for expression in ('isBillManual < 1', 'isbillManual < 1'):
            self.assertTrue(resolver._condition(expression)['passed'])
        nodes, rendered = resolver._markup('<comms-data>$Data{"Id":"isbillManual"}</comms-data>')
        self.assertEqual(rendered, '0')
        self.assertEqual(nodes[0]['name'], 'isBillManual')
        self.assertEqual(resolver.warnings, [])

    def test_valid_json_condition_with_formatting_keeps_nested_target_markup(self) -> None:
        resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', {'name': 'Alice'})
        target = '<p>Dear <comms-data>$Data{"Id":"Name"}</comms-data></p><p>Welcome</p>'
        markup = '<comms-cond>$Cond' + json.dumps({
            'Condition': '<span>Name</span> empty false', 'Text': target,
        }) + '</comms-cond>'
        nodes, rendered = resolver._markup(markup)
        self.assertTrue(nodes[0]['passed'])
        self.assertEqual(rendered, 'Dear Alice\nWelcome\n')
        self.assertEqual(resolver.warnings, [])

    def test_warnings_identify_each_content_fragment_even_for_cached_unknown_fields(self) -> None:
        for name in ('header-content', 'address-content'):
            (self.cache / f'contents/{name}/versions/1.0/{name}.blob').write_text(
                '<p>intro</p>\n<noscript></noscript>'
                '<comms-cond>$Cond{"Condition":"Missing < 1","Text":"yes"}</comms-cond>\n'
                '<comms-cond>$Cond{"Condition":"Missing > 1","Text":"no"}</comms-cond>\n'
                '<comms-cond>$Cond{broken}</comms-cond>')
        resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', {'show': True})
        result = resolver.resolve('header')
        resolver._content('address-content', layout_context='another-layout')
        for name, layout in (('header-content', 'header'), ('address-content', 'another-layout')):
            warnings = [warning for warning in resolver.warnings if f'content: {name};' in warning]
            self.assertEqual(len(warnings), 3)
            for index, warning in enumerate(warnings, 1):
                self.assertIn(f'fragment: {index}', warning)
                self.assertIn(f'layout: {layout}', warning)
                self.assertIn('document: Doc', warning)
                self.assertIn(f'{name}.blob', warning)
            self.assertIn('condition: Missing < 1', warnings[0])
            self.assertIn('line: 2', warnings[0])
        malformed = result['layout']['children'][0]['children'][2]
        self.assertEqual(malformed['raw'], '$Cond{broken}')
        self.assertEqual(malformed['location']['fragment'], 3)
        self.assertIn('Could not parse', malformed['warning'])

    def test_plain_text_preserves_comparison_symbols(self) -> None:
        self.assertEqual(LayoutResolver._plain('<p>value < 1 and other > 0</p>'), 'value < 1 and other > 0\n')

    def test_wrapped_filtered_length_counts_matches_in_nested_bill_arrays(self) -> None:
        path = "$.length($..billCalcLineList[?(@.cmElements.chargeType=='EC')].length())"
        template = {
            'Documents': [{'$$Id': 'Doc'}],
            'Fields': [{'Name': 'hasEC', 'Path': path}],
        }
        blob = self.cache / 'contents/header-content/versions/1.0/header-content.blob'
        blob.write_text('<comms-cond>$Cond{"Condition":"hasEC > 0","Text":"Energy Charge"}</comms-cond>')
        for charge_groups, expected in (([['EC']], 1), ([['EC', 'OTHER'], ['EC']], 2),
                                         ([['OTHER']], 0), ([[]], 0), ([], 0)):
            with self.subTest(charge_groups=charge_groups):
                payload = {'billPrint': {'premises': [
                    {'billCalcLineList': [{'cmElements': {'chargeType': charge}} for charge in charges]}
                    for charges in charge_groups]}}
                resolver = LayoutResolver(self.cache, 'Pkg', 'Doc', payload, assembly_template=template)
                check = resolver._condition('hasEC > 0')
                self.assertEqual(check['operands'][0]['values'], [expected])
                self.assertEqual(check['passed'], expected > 0)
                rendered = resolver.resolve('header')['layout']['children'][0]['rendered']
                self.assertEqual(rendered, 'Energy Charge' if expected else '')

    def test_open_package_template_and_cached_layout_choices(self) -> None:
        template = {
            "Documents": [{"$$Id": "Doc", "Condition": "$[?(@.show == true)]"}],
            "Fields": [{"Name": "Name", "Path": "$.name"}, {"Name": "Address", "Path": "$.address"}],
        }
        resolver = LayoutResolver(
            self.cache, "Pkg", "Doc", {"show": True, "name": "ABCDE"},
            effective_date="2026-09-25", assembly_template=template,
        )
        self.assertEqual(("1.0", ["header"]), resolver.available_layouts())
        self.assertEqual(
            "ABC\npage one\none page total\ngrid page one\nname present",
            resolver.resolve("header")["layout"]["children"][0]["rendered"],
        )


if __name__ == "__main__":
    unittest.main()
