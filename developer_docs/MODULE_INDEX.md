# Указатель модулей и символов

Снимок исходников 09.12.2026. Смысл и текущий/исторический статус — в [ARCHITECTURE.md](ARCHITECTURE.md). Имена символов сняты статически; наличие функции не доказывает её вызов из панели.

## corel_alpha

### [aspire_check.py](../corel_alpha/aspire_check.py)

Verify native Aspire round trips without equating path count with geometry.

`entities`; `native_layer_name`; `layer_inventory`; `model_digest`; `read_spans`; `compare_roundtrip`

### [build.py](../corel_alpha/build.py)

Build the native CorelDXF beta panel, worker and installer.

`main`

### [contained_duplicates.py](../corel_alpha/contained_duplicates.py)

Whole open subpaths proved redundant against one retained closed outline.

`nearest`; `contains`; `covered`; `groups`

### [create_test_cases.py](../corel_alpha/create_test_cases.py)

Explicitly invoked live Corel test corpus; creates a new, separate CDR.

`main`

### [cutting.py](../corel_alpha/cutting.py)

Cutting profiles and non-destructive preparation plans, in millimetres.

`excluded_from_check`; `profile_settings`; `curve_bounds`; `trash_plan`

### [diagnostics.py](../corel_alpha/diagnostics.py)

Alpha diagnostics, including narrow backtracking spikes between straight edges.

`quarantine_plan`; `group_markers`; `audit_alpha`

### [dxf_topology.py](../corel_alpha/dxf_topology.py)

Analytic check of a second crossing between consecutive circular spans.

`mixed_source_crossings`; `written_self_crossings`; `arc`; `on_arc`; `circle_points`; `adjacent_arc_crossings`; `tangent_return_contacts`

### [export_review.py](../corel_alpha/export_review.py)

Present the final verification separately from discarded calculation attempts.

`describe`

### [film_layers.py](../corel_alpha/film_layers.py)

DXF layer routing for the user's film palette; never edits source geometry.

`nearest_aci`; `colour_artwork`; `film_layer_name`; `layout`; `assign_layer_colors`; `split_existing_dxf`

### [geometry_guard.py](../corel_alpha/geometry_guard.py)

Stage-local geometry regression guard. Never modifies the input contours.

`identify`; `keys`; `polygon`; `area`; `point_in`; `nesting`; `covered_overlap`; `rounded_overlap_continuations`; `source_branch_contact`; `written_tip_regressions`; `regressions`; `guarded`

### [loop_repair.py](../corel_alpha/loop_repair.py)

Local return-loop proposals. De Casteljau trimming retains both outer tails.

`split`; `trim`; `coefficients`; `self_crossing`; `samples`; `adjacent_crossing`; `propose`

### [native_acceptance.py](../corel_alpha/native_acceptance.py)

Independent analytic diagnostic of every line/circle span in a written DXF.

`cross`; `sub`; `line_parameter`; `in_span`; `circle_hits`; `hits`; `check`; `reviewed_overlaps`

### [near_duplicates.py](../corel_alpha/near_duplicates.py)

Closed equal contours under a small translation; never overlap-only removal.

`near_duplicate_plan`

### [path_prepare.py](../corel_alpha/path_prepare.py)

Coordinate-only export preparation; never modifies the Corel document.

`tip_direction`; `without_plan`; `join_paths`; `checked_join`; `remaining_join_pairs`; `new_critical`; `order_paths`

### [publish_beta.py](../corel_alpha/publish_beta.py)

Publish source, release, beta channel and shared mirror as one verified operation.

`digest_file`; `verify_package`; `atomic_json`; `mirror_shared`; `SafeRedirect` (`redirect_request`); `GitHub` (`__init__`, `request`); `source_files`; `publish_sources`; `git`; `publish_local_sources`; `sync_local_channel`; `verify_stabilization`; `public_json`; `verify_public_release`; `publish_release`; `publish_channel`; `main`

### [setup_alpha.py](../corel_alpha/setup_alpha.py)

Per-user native beta installer. No VBA, VSTA or elevation required.

`installations`; `running`; `install`; `launch`; `main`

### [short_repair.py](../corel_alpha/short_repair.py)

Conservative short-edge repair proposals; original coordinates stay untouched.

`short_length`; `propose`

### [stabilize.py](../corel_alpha/stabilize.py)

Private drawing regression suite. Coordinates and generated DXFs stay local.

`digest`; `runtime_digest`; `write`; `prepare`; `fingerprint`; `travel`; `route_invariants`; `run_case`; `checked_case`; `main`

### [updates.py](../corel_alpha/updates.py)

Native beta updates: GitHub plus shared folder, verified before execution.

`version`; `validate`; `urlopen`; `remote_manifest`; `shared_folder`; `check`; `stage`

### [worker.py](../corel_alpha/worker.py)

Alpha geometry worker. Receives coordinates only; never connects to Corel.

`atomic_json`; `validate`; `process`; `main`

### [workspace.py](../corel_alpha/workspace.py)

Register an independent WPF docker in a closed Corel user workspace.

`merge_workspace`

### [zero_separation.py](../corel_alpha/zero_separation.py)

Plans for separating exactly constant segments without moving any geometry.

`plan_zeros`; `without_zeros`

## engine

### [closed_route.py](../engine/closed_route.py)

Exact shortest connections for a small set of reversible open contours.

`oriented_segments`; `shortest_closed_route`

### [continuous_vectors.py](../engine/continuous_vectors.py)

Edge-disjoint trails of a vector network; never repeat a cutting edge.

`continuous_vectors`; `continuous_summary`; `corel_segments`; `same_vectors`

### [contour_dxf.py](../engine/contour_dxf.py)

One connected DXF polyline per source subpath, with bounded approximation.

`distance_to_chord`; `polyline_vertices`; `requires_closed`

### [convert_cdr.py](../engine/convert_cdr.py)

Read CorelDRAW through COM; export millimetre DXF without flattening curves.

`bezier`; `split`; `circle_fit`; `rgb`; `convert`; `main`

### [corel_connection.py](../engine/corel_connection.py)

Select the Corel version belonging to this installed runtime.

`version_label`; `configured_major`; `connect`

### [corel_geometry.py](../engine/corel_geometry.py)

Decode Corel's bulk CurveElement array without per-node COM round trips.

`decode_subpath`

### [duplicate_geometry.py](../engine/duplicate_geometry.py)

Conservative full-object duplicates, independent of traversal direction.

`minimum_rotation`; `contour_key`; `duplicate_groups`; `duplicate_removals`

### [import_options.py](../engine/import_options.py)

Compact import settings; no informational confirmation dialogs.

`parse_tolerance`; `choose_options`

### [import_progress.py](../engine/import_progress.py)

Responsive progress window; Corel COM runs in a separate worker process.

`ConversionCancelled`; `ProgressWriter` (`__init__`, `__call__`); `run_with_progress`

### [marker_layout.py](../engine/marker_layout.py)

Collision-free number boxes; markers themselves retain exact coordinates.

`overlaps`; `place_label`

### [network_route.py](../engine/network_route.py)

Prototype: tolerance-bounded closed routes through a crossing vector network.

`lerp`; `cross`; `sub`; `split`; `value`; `derivative`; `portion`; `samples`; `refine`; `build_network`; `closed_network`

### [optimize_curves.py](../engine/optimize_curves.py)

Merge original cubic spans only after a continuous error-bound check.

`split_at`; `restrict`; `bounded_difference`; `tangent`; `fit`; `optimize`

### [route_order.py](../engine/route_order.py)

Order vector contours without changing their geometry or direction.

`route_length`; `optimize_route`; `join_summary`

### [save_outputs.py](../engine/save_outputs.py)

Publish checked import files beside the source, retaining replaced versions.

`io_path`; `display_path`; `publish_file`; `check_source`; `prepare_outputs`; `publish_job`

### [vector_audit.py](../engine/vector_audit.py)

Non-mutating planar vector diagnostics; curved intersections are candidates.

`require_complete`; `flatten`; `cross`; `intersection`; `overlap_span`; `audit`; `_audit_layer`; `ambiguous_endpoints`

## corel_export

### [build_icon.py](../corel_export/build_icon.py)

Build a small vector toolbar symbol and raster previews from the same paths.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [build_macro.py](../corel_export/build_macro.py)

Build a GMS through Corel's VBA API; never change macro security settings.

`build`

### [build_setup.py](../corel_export/build_setup.py)

Build the one-file designer installer after building the converter and GMS.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [check_pipeline.py](../corel_export/check_pipeline.py)

One live-document audit shared by inspection and export.

`export_check_result`; `SharedCheck` (`__init__`, `run`)

### [corel_performance.py](../corel_export/corel_performance.py)

Restore Corel's redraw mode on success, cancellation, and COM errors.

`paused_redraw`

### [demo_closed_route.py](../corel_export/demo_closed_route.py)

Create a visible before/after example without modifying the user's drawing.

`make_piece`; `shifted`; `draw`; `label`; `same_cycle`

### [demo_network_route.py](../corel_export/demo_network_route.py)

Visible crossing-network examples at two tolerances, on a new document.

`example`; `validate`; `main`

### [demo_open_network.py](../corel_export/demo_open_network.py)

Verify the user's tail-first, no-repeat traversal on the crossing demo.

`calculate`; `main`

### [error_report.py](../corel_export/error_report.py)

Keep export failure reports beside the designer's drawing when possible.

`write_error_report`

### [export_dxf.py](../corel_export/export_dxf.py)

Standalone runtime for the CorelDRAW DXF macro (no Aspire dependency).

`read_request`; `GeometryBlocked`; `validation_message`; `progress_text`; `export_request`; `main`

### [export_panel.py](../corel_export/export_panel.py)

Inline export UI. Geometry validation and atomic publication stay in export_dxf.

`ExportPanel` (`__init__`, `theme`, `allows_inspection`, `append`, `start`, `preflight_done`, `prepare_conversion`, `preparation_done`, `worker`, `cancel`, `choose`, `finish`, `poll`, `open_log`)

### [hotkey_settings.py](../corel_export/hotkey_settings.py)

Assign a native Corel shortcut while its workspace is safely closed.

`key_tuple`; `key_label`; `event_key`; `workspace_xml`; `main_table`; `assignments`; `command_names`; `patch_workspace`; `corel_running`; `apply_closed`; `run`

### [package_release.py](../corel_export/package_release.py)

Assemble the standalone designer distribution after PyInstaller/GMS builds.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [report_dialog.py](../corel_export/report_dialog.py)

One real email-report action for runtime errors and delivery smoke tests.

`create_report`; `show_failure`; `show_report`; `attach_callback_errors`; `delivery_self_test`

### [setup_checks.py](../corel_export/setup_checks.py)

Bounded Corel capability checks, isolated from the installer UI.

`discover`; `validate_binary`; `repair_path`; `vba_packages`; `verify_package`; `install_vba`; `probe`; `run_probe`

### [setup_corel.py](../corel_export/setup_corel.py)

Per-user installer. Corel must be closed before committing workspace changes.

`corel_executable`; `corel_running`; `running_corel_paths`; `detect_installations`; `launch_corel`; `wait_for_corel_exit`; `install`; `main`

### [setup_report.py](../corel_export/setup_report.py)

Persistent installer diagnostics and direct email delivery, without secrets.

`redact`; `system_info`; `msi_errors`; `SetupReport` (`__init__`, `add`, `error`, `save`, `package`); `send_report`

### [startup_guard.py](../corel_export/startup_guard.py)

Bounded GUI startup; recovery never terminates or changes CorelDRAW.

`log_startup`; `StartupGuard` (`__init__`, `start`, `_watch`, `ready`); `wait_for_previous_process`; `restart_command`; `recover_startup`

### [ui_shell.py](../corel_export/ui_shell.py)

Shared beta UI styling and explicit email feedback.

`settings_path`; `load_theme`; `apply_theme`; `save_theme`; `clean_log`; `latest_log`; `feedback`

### [update_manager.py](../corel_export/update_manager.py)

Background release discovery and explicitly confirmed installation.

`read_url`; `github_release`; `check_latest`; `automatic_release`; `stage_update`; `version_tuple`; `settings_file`; `update_folder`; `check_release`; `validate_info`; `stage_release`; `main`

### [vector_tools.py](../corel_export/vector_tools.py)

Corel inspection with automatic duplicate quarantine and undoable joining.

`check_summary`; `layer_check_summary`; `excluded_layer`; `draw_issue_symbol`; `CorelSession` (`__init__`, `current`, `shape_contours`, `snapshot`, `digest`, `unchanged`, `focus`, `marker_layers`, `clear_marks`, `refresh_marks`, `mark`, `_replace_marks`, `move_duplicates`, `quarantine_duplicates`, `join_selection`, `join_skipped_summary`, `_prepare_join_parts`, `prepare_join`, `apply_join`, `_apply_join`); `prepare_export_request`; `main`

### [verify_auto_duplicates_live.py](../corel_export/verify_auto_duplicates_live.py)

Regression checks for automatic quarantine in disposable Corel documents.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_auto_installer_live.py](../corel_export/verify_auto_installer_live.py)

Opt-in end-to-end EXE test. Installs locally; uses only an owned empty Corel.

`digest`; `wait_until`; `close_owned_empty`; `finish_close`; `main`

### [verify_auto_update.py](../corel_export/verify_auto_update.py)

Exercise automatic-update UI without downloads or installer launches.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_beta_ui.py](../corel_export/verify_beta_ui.py)

Check beta layout against a live document without changing its vectors.

`create_root`

### [verify_check_scope_live.py](../corel_export/verify_check_scope_live.py)

Prepare an isolated two-layer document for installed scope controls.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_continuous_installed.py](../corel_export/verify_continuous_installed.py)

Prepare/check a disposable document for the installed GUI Apply test.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_continuous_live.py](../corel_export/verify_continuous_live.py)

Test the integrated Apply and Undo on disposable Corel documents/copies.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_current_document.py](../corel_export/verify_current_document.py)

Read-only check of the open drawing, with a temporary export and a time limit.

`progress`

### [verify_duplicate_ui_live.py](../corel_export/verify_duplicate_ui_live.py)

Exercise the checker and its confirmation flow using a disposable document.

`children`; `create_root`

### [verify_duplicates_live.py](../corel_export/verify_duplicates_live.py)

Destructive operations are tested only in a disposable Corel document.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_export_journal.py](../corel_export/verify_export_journal.py)

Bounded Tk smoke test; no Corel calls or production files are used.

`verify`

### [verify_export_regression.py](../corel_export/verify_export_regression.py)

Recheck a retained failed-job snapshot without replacing the user's DXF.

`main`

### [verify_export_window.py](../corel_export/verify_export_window.py)

Manual UI smoke test: long error text, no conversion or user-file writes.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_frozen_duplicates.py](../corel_export/verify_frozen_duplicates.py)

Manual installed-binary smoke test: run Check, inspect, then close plugin.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_frozen_inline.py](../corel_export/verify_frozen_inline.py)

Manual smoke test: click Export in the installed UI, then close that UI.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_group_join_live.py](../corel_export/verify_group_join_live.py)

Exercise grouped joins only on disposable Corel documents.

`select`

### [verify_info_text_live.py](../corel_export/verify_info_text_live.py)

Live regression: INFO text is outlined only in the export copy.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_inline_export_live.py](../corel_export/verify_inline_export_live.py)

Exercise VBA snapshots and the inline exporter on a disposable Corel document.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_installed_auto_duplicates.py](../corel_export/verify_installed_auto_duplicates.py)

Installed UI smoke test. Click Check, inspect results, then close plugin.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_join_live.py](../corel_export/verify_join_live.py)

Verify joining on a disposable drawing, including preview and Undo.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_live.py](../corel_export/verify_live.py)

Opt-in integration test using disposable documents, never user drawings.

`main`

### [verify_markers_live.py](../corel_export/verify_markers_live.py)

Opt-in marker replacement integration test in a disposable Corel document.

`main`

### [verify_network_demo.py](../corel_export/verify_network_demo.py)

Read back the actual saved Corel routes and compare every control point.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_progress_live.py](../corel_export/verify_progress_live.py)

Live progress and service-layer exclusion on a disposable document.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_route_live.py](../corel_export/verify_route_live.py)

Verify route ordering and real drawing geometry on a disposable saved copy.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [verify_snapshot_events_live.py](../corel_export/verify_snapshot_events_live.py)

Opt-in COM regression: save/export while the GUI apartment receives events.

`main`

### [verify_text_outlines_live.py](../corel_export/verify_text_outlines_live.py)

Check text export on disposable documents and a copy of the open drawing.

`main`

### [verify_versions_live.py](../corel_export/verify_versions_live.py)

Opt-in version smoke test using a disposable document only.

`main`

### [version.py](../corel_export/version.py)

Bump for every released installer; never overwrite a published version.

Скрипт с исполняемым кодом на уровне модуля; перед запуском изучить побочные действия.

### [workspace_install.py](../corel_export/workspace_install.py)

Merge our toolbar into a closed Corel workspace without resetting it.

`merge_workspace`

## C# / нативная панель

[AlphaPanel.cs](../corel_alpha/AlphaPanel.cs): `RouteReportPresentation`, `NativeDispatcherBridge`, `ExportProgressWindow`, `UserActionRequiredException`, `AlphaPanel`.

`RouteReportPresentation.Rows/Text` переводят послойный отчёт мм → м, суммируют до округления и форматируют таблицу окна/текст журнала. `ExportProgressWindow.SetRouteReport` строит таблицу внутри прокручиваемого журнала. `AlphaPanel.ShowUpdateInfo` показывает выделенную кнопку только при `available=true`; `UpdateAction` скачивает, проверяет и запускает установщик через worker. Это представление результатов, не изменение геометрических алгоритмов.

Основные узлы: `Run`, `RunOnUi`, `StartOnCorelThread`, `Capture`, `OpenCaptureCopy`, `ValidateCopyIds`, `RestoreCaptureSource`, `ReadShape`, `Work`, `Quarantine`, `SeparateZeros`, `ShowIssues`, `ConfirmExport`, `CheckUpdates`, `UpdateAction`. Сетевую геометрию здесь не искать: текущая цепочка вызывает `path_prepare`.

## VBA / архив

`corel_export/ExportDXF.bas`, `ContourCheck.bas`, `HotkeyBridge.bas`, `Install.vbs` — прежняя VBA-ветка. Не пересобирать GMS текущей панели: ей VBA не нужен.

## Ресурсы и правила

- `corel_alpha/assets/film-layers-example.png` — существующий публичный пример памятки, встроенный в DLL.
- `corel_alpha/README_RU.txt`, корневые текстовые правила — упаковываемая справка.
- `releases/beta.json` — публичный указатель канала, изменяется издателем.
- `requirements.txt`, `LICENSE`, `corel_export/icons/` — зависимости, лицензия и иконки.
- Корневые `build.py`, `publish_release.py`, `repair_toolbar.py` относятся к исторической упаковке/обслуживанию: перед запуском изучить назначения.
