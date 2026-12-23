# Konfiguracja — zasady szczegółowe

Część zasad z [CONTEXT.md](../../CONTEXT.md), czytana przed zmianą w tym obszarze.

## Konfiguracja: `config.toml` vs `.env` (DOC-30)

- **Konfiguracja niewrażliwa** (symbole, progi, flagi, modele, budżety, harmonogramy
  eksperymentów) żyje w commitowanym `config.toml` — jedyne źródło prawdy, wersjonowane
  i walidowane przez `Settings` (klucz spoza `Settings` = błąd startu). Nie dopisuj jej do
  `.env` ani do YAML-a workflowów.
- **`.env` i `.env.example`** zawierają wyłącznie sekrety (klucze API, tokeny, URL-e baz,
  adresy odbiorców) oraz przełączniki środowiska `DB_WRITES_ENABLED` i
  `PAID_CALLS_ENABLED`. W `.env.example` sekrety mają tylko placeholdery (`sk-...`,
  `re_...`, `https://twoj-projekt.supabase.co`, `you@example.com`); nowy sekret w `.env`
  = ten sam klucz z placeholderem w `.env.example` w tym samym kroku.
- **Flagi wygasają** (`*_enabled`, poza `DB_WRITES_ENABLED` i `PAID_CALLS_ENABLED`): flaga
  włączona od 30 dni, z zastosowaną migracją, jest wciągana w kod (inline); flaga wyłączona od
  90 dni jest wycofywana albo dostaje datowaną decyzję w `docs/decisions.md` z datą „Review by”.
  Nowa flaga niczego nie obniża i mieści się w `FLAG_BASELINE`
  (`tests/test_quality_gate_sync.py`) tylko przez wycofanie innej; procedura jest w
  `.maister/docs/standards/global/project-rules.md` („Flags Retire on a Clock”).
- Sygnał, że robisz to dobrze: `.env` i `.env.example` mają ten sam zestaw kluczy,
  a różnią się wyłącznie wartościami sekretów.
