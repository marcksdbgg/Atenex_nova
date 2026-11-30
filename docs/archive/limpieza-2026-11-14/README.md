# Limpieza del 2026-11-14 (aprobada por el usuario)

Archivos borrados (irreversible):
- atenex_nova-before-trace-sanitize-20260905.db (2702176256 bytes)
- atenex_nova-before-trace-sanitize-20260905.db-shm (32768 bytes)
- atenex_nova-before-trace-sanitize-20260905.db-wal (0 bytes)
- atenex_nova-pre-summary-repair-20260822.db (2688671744 bytes)
- atenex_nova-pre-summary-repair-20260822.db-shm (32768 bytes)
- atenex_nova-pre-summary-repair-20260822.db-wal (0 bytes)
- tmp-audit-debug/ (44K: una subida de prueba y sus páginas visuales)
- storage/ en la raíz (solo carpetas vacías; STORAGE_ROOT apunta a backend/storage)
- backend/scratch/ (scripts ad hoc de junio: benchmark_query, deep_clean, fix_db, inspect_db, monitor_ingestion, resolve_missing_paths, seed_turbovec)
- git rm de 7 archivos sueltos en backend/: test_docling.py, test_reranker.py, test_splade.py, test_out.json, test_sample.md, update_mem_enrichment.py, update_orchestrator.py (recuperables desde git)
- 654 colecciones Qdrant huérfanas (1 356 puntos), lista en qdrant-huerfanas.json

Conservado: la colección viva de SQLite, atenex_legal_aj04_*, atenex_repo_*, pages_visual, el historial de SQLite.
- scripts/: NO se movió. El disco (/mnt/ssd) no admite enlaces simbólicos, y ~60 experimentos congelados ponen `Atenex_nova/scripts` en sys.path; se dejó en su lugar.
