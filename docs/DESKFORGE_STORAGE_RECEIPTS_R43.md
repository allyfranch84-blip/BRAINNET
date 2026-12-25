# R43 — persistência comprovada de pontos DeskForge

O recibo anterior podia indicar SAVED após somente atualizar a memória do processo: a escrita não retornava resultado e falhas de armazenamento eram suprimidas. Não houve evidência de falha de disco no computador do usuário; foi uma lacuna identificada por revisão de código.

- Um ponto espacial nativo corroborado recebe DESKFORGE_HOTSPOT_SAVED apenas quando o arquivo local foi escrito, sincronizado e substituído atomicamente. Sem caminho ou com falha de escrita, pode ser usado na sessão como DESKFORGE_HOTSPOT_SESSION_ONLY. Nenhuma imagem ou conteúdo bruto é salvo.
- REOBSERVED distingue pontos que foram efetivamente persistidos ou carregados do arquivo daqueles disponíveis somente na sessão. Uma coordenada antiga salva não certifica um ponto atualizado cuja gravação falhou. A geometria e hit-test ainda são revalidados; não há nova autorização de entrada.
- Orçamento visual insuficiente e ausência de modelo local disponível possuem recibos separados.

Testes cobrem escrita normal e recarga, ausência de caminho, falha de substituição e falha ao atualizar coordenada já persistida. A operação real e o reaproveitamento após reinício permanecem pendentes de confirmação no Windows.
