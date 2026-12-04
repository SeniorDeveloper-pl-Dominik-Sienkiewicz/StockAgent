-- =====================================================================
-- 086_paper_trades_expired.sql — trzeci powód zamknięcia pozycji: `expired` (D-22).
-- Uruchom PO 073 (i migracjach wcześniejszych), workflow „🗄️ DB Migrate (manual)”.
--
-- PO CO: predykcja starsza niż okno oceny reflect dostaje flagę `expired_unverified`
-- (WIA-49) i nigdy nie zostanie rozliczona, więc jej pozycja w `paper_trades` wisiałaby
-- otwarta na zawsze. Fast Loop zamyka taką pozycję po cenie wejścia z PnL 0 i powodem
-- `expired`; krzywa kapitału bierze tylko `settled`, więc wygaśnięcie jej nie zmienia.
-- Ograniczenie z 073 dopuszcza tylko `settled` i `stale_quote` — przed tą migracją
-- zamknięcie odbija się od CHECK, Fast Loop loguje błąd i ponawia w kolejnym przebiegu.
--
-- Uprawnienia bez zmian: tabela, RLS i triggery z 073 zostają.
--
-- Idempotentne: DROP CONSTRAINT IF EXISTS + ADD CONSTRAINT można powtarzać.
-- =====================================================================

ALTER TABLE paper_trades DROP CONSTRAINT IF EXISTS paper_trades_exit_reason_known;
ALTER TABLE paper_trades ADD CONSTRAINT paper_trades_exit_reason_known
    CHECK (exit_reason IN ('settled', 'stale_quote', 'expired'));
