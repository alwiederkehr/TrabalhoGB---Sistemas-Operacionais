# Simulador de Memória Virtual com Paginação

Trabalho da disciplina de **Sistemas Operacionais**. Implementa, em Python, um
simulador de memória virtual paginada com **MMU**, **tabela de páginas**,
**tradução de endereços**, **tratamento de falta de página** e **substituição
de páginas pelo algoritmo LRU**, usando **processos leves (threads)** no
paradigma **produtor/consumidor**.

---

## 1. Especificação do sistema (conforme o enunciado)

| Parâmetro             | Valor      | Consequência                                  |
|-----------------------|------------|-----------------------------------------------|
| Memória virtual       | 1 MB       | 1 048 576 bytes → **128 páginas**             |
| Memória principal      | 64 KB      | 65 536 bytes → **8 frames**                    |
| Tamanho de página/frame | 8 KB     | 8 192 bytes → **offset de 13 bits**           |
| Número de páginas     | 128        | endereço de página usa **7 bits**             |
| Número de frames      | 8          | endereço de frame usa **3 bits**              |

Como há **128 páginas para apenas 8 frames**, no máximo 8 páginas ficam
residentes ao mesmo tempo. Isso torna as faltas de página (e a substituição)
frequentes — ideal para demonstrar o funcionamento do simulador.

---

## 2. Tradução de endereços (MMU)

O endereço é dividido em campo de **página/frame** + **offset**:

```
Endereço virtual (20 bits):  [  página : 7 bits  ][      offset : 13 bits      ]
Endereço físico  (16 bits):  [ frame : 3 bits ][      offset : 13 bits      ]
```

A MMU traduz com aritmética simples (o offset é preservado):

```
pagina          = endereco_virtual >> 13          # divide por 8192
offset          = endereco_virtual & 0x1FFF        # resto da divisão por 8192
frame           = tabela_paginas[pagina].frame
endereco_fisico = (frame << 13) | offset
```

---

## 3. Arquitetura / componentes

| Componente              | Papel                                                                 |
|-------------------------|-----------------------------------------------------------------------|
| `BackingStore`          | "Disco": guarda o conteúdo das 128 páginas (origem das cópias).       |
| `EntradaTabelaPaginas`  | Bit de presença + frame que contém a página.                          |
| `MemoriaPrincipal`      | Vetor de 8 frames; registra qual página ocupa cada frame.             |
| `MMU`                   | Traduz endereços, detecta/trata falta de página, aplica o LRU.        |
| `Processo` (Thread)     | Processo leve **produtor**: gera acessos e os coloca na fila.         |
| `queue.Queue`           | Fila compartilhada do paradigma produtor/consumidor.                  |
| `threading.Lock`        | Protege as estruturas compartilhadas (tabela de páginas e frames).    |

---

## 4. Técnicas escolhidas

- **Multithreading:** cada processo leve é uma `threading.Thread`.
- **Produtor/consumidor:** os processos produzem requisições de acesso
  (endereços virtuais) numa fila; a MMU consome essas requisições, traduz os
  endereços e trata as faltas.
- **Lock:** a tradução de um acesso (decomposição → falta → atualização da
  tabela) é executada de forma atômica sobre as estruturas compartilhadas,
  garantindo consistência mesmo com múltiplos processos concorrentes.

---

## 5. Algoritmo de substituição: LRU (Least Recently Used)

Quando ocorre uma falta de página e **não há frames livres**, é preciso
escolher uma página para sair. O algoritmo escolhido foi o **LRU**: a vítima é
sempre a página **usada há mais tempo**.

**Por que LRU e não FIFO?**

O LRU se baseia no **princípio da localidade temporal**: uma página acessada
recentemente tende a ser acessada de novo em breve. O FIFO ignora isso e
remove a página mais *antiga*, mesmo que ela esteja sendo muito usada — podendo
expulsar justamente uma página "quente" e causar uma nova falta logo em
seguida. O LRU aproxima melhor o comportamento real dos programas e tende a
produzir menos faltas.

Na execução de demonstração isso fica visível: a **página 0** é a primeira a
ser carregada, mas como um processo a acessa novamente, o LRU a trata como
"recente" e **não a escolhe como vítima na primeira substituição** — algo que o
FIFO faria.

Implementação: uma fila de recência (`ordem_uso`) mantém as páginas residentes
ordenadas da **menos** recentemente usada (à esquerda) à **mais** recentemente
usada (à direita). A cada acesso (acerto ou carga) a página vai para o fim; na
substituição, a vítima é a do início.

---

## 6. Como executar

Requisito: **Python 3** (sem bibliotecas externas).

```bash
python3 simulador_memoria.py
```

---

## 7. Exemplo de saída (trecho)

```
[P1] Acesso #1  EV=0x0000a (10)  ->  página=0  offset=10
        *** FALTA DE PÁGINA na página 0 ***
        frame livre encontrado: frame 0
        página 0 carregada no frame 0 (tabela de páginas atualizada)
        EF=0x000a (10)  ->  frame=0  offset=10
        CONTEÚDO: DADOS<<pagina 000>>

[P1] Acesso #2  EV=0x000c8 (200)  ->  página=0  offset=200
        ACERTO  -> página 0 já está no frame 0 (recência atualizada)
        ...

[P1] Acesso #5  EV=0x06001 (24577)  ->  página=3  offset=1
        *** FALTA DE PÁGINA na página 3 ***
        sem frames livres -> SUBSTITUIÇÃO (LRU)
        vítima: página 4 (menos recentemente usada; liberou o frame 1)
        página 3 carregada no frame 1 (tabela de páginas atualizada)
        ...
```

Ao final é exibido um **relatório** com a ocupação dos 8 frames, a tabela de
páginas, a ordem de uso (LRU → MRU) e estatísticas (acessos, acertos, faltas,
substituições e taxa de faltas).

> Observação: por usar threads, a ordem exata de intercalação entre P1 e P2
> pode variar levemente entre execuções; o comportamento e os totais
> permanecem corretos.

---

## 8. Como o projeto atende aos critérios de avaliação

| # | Critério                                   | Onde está no projeto                                              |
|---|--------------------------------------------|------------------------------------------------------------------|
| 1 | Clareza da apresentação                    | Vídeo + este README                                              |
| 2 | Aderência ao enunciado                     | Constantes da seção 1 (1 MB / 64 KB / 8 KB)                      |
| 3 | Modelagem da memória virtual (1 MB)        | 128 páginas, endereço virtual de 20 bits                        |
| 4 | Modelagem da memória principal (64 KB)     | classe `MemoriaPrincipal` (8 frames)                            |
| 5 | Tabela de páginas                          | `EntradaTabelaPaginas` + lista de 128 entradas                  |
| 6 | Tradução de endereços                      | `MMU.traduzir` (página/offset → frame/offset)                   |
| 7 | Detecção/tratamento de falta de página     | `MMU.traduzir` (bit de presença) + `MMU._tratar_falta`          |
| 8 | Carregamento de páginas                    | `_tratar_falta` (primeiro frame livre + atualização da tabela)  |
| 9 | Algoritmo de substituição                  | LRU em `_tratar_falta` + `_marcar_uso`                          |
| 10| Visualização dos resultados                | Logs por acesso + relatório final                               |

---

## 8. Estrutura do repositório

```
.
├── simulador_memoria.py   # código-fonte do simulador
├── README.md              # este arquivo
└── (link do vídeo)        # apresentação no YouTube/arquivo
```

## Autor

➡️ **Arthur Lima Wiederkehr**
