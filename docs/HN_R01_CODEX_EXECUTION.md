# R01 — Chat 2: execução focal após entrega do encoder

## Estado
Chat 1 em 2566bdfa990817937cd9ac674279b6430ef5e1bb publicou contrato brainnet.r01.embeddings.v1 e 30 frases piloto. Relato recebido no log: 61/61 testes Windows, 3,49 s, SHA 92fcfadf69e81cc00e3fc099012e243634143e6f, inclui HN05a; não é execução deste chat. E5 revisão relatada 614241f622f53c4eeff9890bdc4f31cfecc418b3; pesos/embeddings ainda pendentes. O objetivo desta ordem é executar, não escrever outro motor. Usar checkout isolado do Chat 2 e janela combinada com Chat 1. Ler diretrizes integralmente. Não editar operação, memória ou configuração.

## Diagnóstico matemático HN04
ScopedWaveField.compare_temporal usa score = cosseno FHRR da consulta + 0,15 * produto interno real com o contexto. Cada vetor de slot tem norma 1; decaimento <=1 e rotação de fase preserva norma. O contexto divide pelo máximo de 5 operações e 5 produtores. Logo, com n slots retidos e mesma dimensão, o módulo do bônus por candidato é <= 0,15*n/25. No piloto de dois eventos, n=2, limite 0,012 por candidato e diferença entre dois bônus <=0,024. Se a margem query-only entre os dois candidatos for superior a 0,024 (mais tolerância numérica), nenhum braço temporal poderá inverter o vencedor. Isso decorre da implementação, não é resultado de inferência. Não alterar strength para fabricar ganho; medir a margem, distinguir episódios elegíveis e casos de empate, e comparar também baselines em vetor real. Se nenhuma consulta for ambígua para o encoder, o piloto não testa a utilidade causal da fase. Não usar o teste para escolher novos parâmetros.

## Execução temporal reproduzível
Usar o encoder E5 Small validado e já carregável pelo Chat 1, em CPU, via LocalMeanEncoder existente. Sem segunda instância Ollama, sem download implícito. Rodar uma vez em processo isolado. Abaixo está uma receita de laboratório para Codex executar/adaptar ao caminho local, não um novo módulo operacional; ainda não foi executada aqui. Guardar stdout fora de A:\BRAINNET e registrar hashes. O corpus contém rótulos visíveis e tempos programados, não é teste cego.

Salvar temporariamente como run_hn_r01.py fora do checkout. Argumentos: raiz do checkout Chat 2, diretório local E5 verificado.

```python
import hashlib, json, sys, time
from pathlib import Path
import numpy as np

root, model_dir = (Path(x).resolve(strict=True) for x in sys.argv[1:3])
sys.path.insert(0, str(root / "BRAIN"))
from semantic_vehicle_retrieval import LocalMeanEncoder
from hn_incremental import PhaseProjection
from hn_wave_calibration import calibrate_frequency
from wave_scope import ScopedWaveField, indexed_task, wave_origin

path = root / "docs/HN_R01_TEMPORAL_CASES.json"
raw = path.read_bytes()
data = json.loads(raw)
assert data["schema"] == "brainnet.hn.r01.scripted_text.v1"
t = time.perf_counter()
encoder = LocalMeanEncoder(model_dir, convention="e5")
load_s = time.perf_counter() - t
texts = list(dict.fromkeys(
    text for rows in data["splits"].values() for r in rows
    for text in [r["query"], *r["candidates"], *(e["text"] for e in r["events"])]
))
vectors = {}
t = time.perf_counter()
for i in range(0, len(texts), 8):
    batch = texts[i:i+8]
    arr = np.asarray(encoder("controle descartado", batch)[1:], dtype=np.float32)
    if arr.ndim != 2 or len(arr) != len(batch) or not np.isfinite(arr).all():
        raise ValueError("INVALID_ENCODER_OUTPUT")
    if np.any(np.linalg.norm(arr, axis=1) <= 1e-12):
        raise ValueError("ZERO_EMBEDDING")
    vectors.update(zip(batch, arr))
extract_s = time.perf_counter() - t
d = len(next(iter(vectors.values())))
assert all(v.shape == (d,) for v in vectors.values())
p = PhaseProjection(d, 1024, seed=42)
splits = {}
for name, rows in data["splits"].items():
    splits[name] = [
        dict(id=r["id"], source_group=r["source_group"],
             events=[dict(at=e["at"], producer=e["producer"],
                          operation=e["operation"], embedding=vectors[e["text"]].tolist())
                     for e in r["events"]],
             query=vectors[r["query"]].tolist(),
             candidates=[vectors[x].tolist() for x in r["candidates"]],
             expected_index=r["expected_index"], query_at=r["query_at"])
        for r in rows
    ]
result = calibrate_frequency(p, **splits)
f = result["selected_frequency_hz"]
def top(scores):
    order = np.argsort(-np.asarray(scores), kind="stable")
    return int(order[0]) if scores[order[0]] - scores[order[1]] > 1e-6 else None
def real_top(query, candidates):
    q = p.unit(query)
    c = np.stack([p.unit(x) for x in candidates])
    return top(c @ q)
details = {}
for name, rows in splits.items():
    details[name] = []
    for r in rows:
        now = [0.]
        field = ScopedWaveField(clock=lambda: now[0])
        with indexed_task("r01-diagnostic"):
            for e in r["events"]:
                now[0] = e["at"]
                with wave_origin(e["producer"]):
                    if not field.observe(e["operation"], p.encode(e["embedding"])):
                        raise RuntimeError("REPLAY_EVENT_REJECTED")
            now[0] = r["query_at"]
            receipt = field.compare_temporal(task_id="r01-diagnostic",
                query=p.encode(r["query"]),
                candidates=[p.encode(x) for x in r["candidates"]], frequency_hz=f)
        if receipt["status"] != "EXPERIMENTAL":
            raise RuntimeError(receipt["status"])
        scores = sorted(receipt["arms"]["query_only"]["scores"], reverse=True)
        details[name].append(dict(id=r["id"], expected=r["expected_index"],
            real_query=real_top(r["query"],r["candidates"]),
            real_last_event=real_top(r["events"][-1]["embedding"],r["candidates"]),
            query_margin=scores[0]-scores[1],
            margin_exceeds_temporal_bound=bool(scores[0]-scores[1] > .024+1e-6),
            arms={k:v["top_index"] for k,v in receipt["arms"].items()}))
print(json.dumps(dict(schema="brainnet.hn.r01.temporal_pilot_result.v1",
    corpus_sha256=hashlib.sha256(raw).hexdigest(), dimension=d,
    prefix="passage: for all texts", load_seconds=load_s,
    extraction_seconds=extract_s, calibration=result, details=details,
    empirical_generalization_verified=False), ensure_ascii=False, indent=2,
    allow_nan=False))
```

Executar com Python do venv de laboratório (ajustar caminhos), redirecionando resultado a diretório isolado:
`python run_hn_r01.py CAMINHO_CHECKOUT_CHAT2 CAMINHO_E5_LOCAL`
Acrescentar ao relatório identidade/revisão/hashes do encoder, RAM RSS pico (null se não medido), versões, contagem real de textos, métricas por braço e por tipo, perdas de acertos, abstenções. A comparação com último evento e margem é diagnóstica; não modifica a calibração existente. Executar ablações de tempo e contexto conforme HN_R01_EMPIRICAL_PROTOCOL.md e teste independente antes de considerar HN05b.

## HN01–03 — consumir a entrega do Chat 1
Quando receber JSON brainnet.r01.embeddings.v1, conferir o SHA256 recebido e o corpus correspondente, IDs/labels/splits/grupos, norma/dimensão e finitude; não misturar convenções. Passar os quatro conjuntos metric_train/prototype_train/validation_eval/test_eval a compare_adapters(PhaseProjection(d,1024,seed=42), FHRRHyperdimensionalEngine(1024), ...). Para HN02 criar protocolo de classes antigas/novas fixado antes de avaliação (não inferir classes pelo resultado); não reutilizar avaliação como treino. O piloto tem poucas amostras e rótulos públicos: serve como smoke com inferência real, não prova de retenção geral. Reportar custo, erros e ganhos; manter baseline real se vencer.

## K05c.0 — ativo oficial localizado
Release oficial YOLOX 0.1.1rc0, asset 42724905, nome yolox_nano.onnx, tamanho 3.659.407 bytes, metadado digest=null na API consultada. Fonte: https://api.github.com/repos/Megvii-BaseDetection/YOLOX/releases/tags/0.1.1rc0 . Documentação: https://github.com/Megvii-BaseDetection/YOLOX/tree/main/demo/ONNXRuntime .
Download oficial: https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx . Download neste ambiente não ocorreu; SHA256 e formato real não verificados. Não inventar hash oficial. Conferir licença e origem; baixar somente em laboratório autorizado, calcular SHA256 local para reprodutibilidade, registrar que não é validação contra digest oficial independente. Em PowerShell de laboratório:
```powershell
$onnx = Join-Path (Get-Location) "yolox_nano.onnx"
Invoke-WebRequest -Uri "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx" -OutFile $onnx
if ((Get-Item $onnx).Length -ne 3659407) { throw "Tamanho inesperado: investigar origem" }
Get-FileHash -Algorithm SHA256 $onnx
```
Após aprovação da procedência, inspecionar ONNX com ferramentas locais confiáveis, conferir cabeça raw e não apenas shape: 1x3x416x416, 1x3549x85, coordenadas raw com grade/stride e classes/objectness já sigmoides. Comparar com demo oficial (não fazer decode duas vezes). Executar OpenCV DNN/adaptador existente em imagens públicas anotadas, comparar caixas por IoU e classe, falsos positivos/negativos, cold/warm. Não usar formato incompatível ou setar configuração global/permanente. Sem imagens e anotações confiáveis, reportar smoke de carregamento apenas. Não capturar desktop.

## Retorno único
Retornar relatório com SHA do checkout, hashes, comando executado, erros concretos, artefatos e resultados. Não iniciar outra etapa HN nem reescrever memória. Se não houver dados/pesos disponíveis, marcar bloqueio empírico; Chat 1 pode integrar a entrega documental segura. Não repetir ordens amplas sem resultado.
