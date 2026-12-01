# Projeto 3 – Privacy Through Homomorphic Encryption

Análise privada de dados de *wearables* de fitness com cifra totalmente homomórfica
(BFV e CKKS com TenSEAL, BGV com Pyfhel).

## Estrutura

```
code/
├── data/
│   ├── dailyActivity_merged.csv        # dados reais (Kaggle, FitBit Fitness Tracker Data)
│   ├── heartrate_seconds_merged.csv
│   ├── weightLogInfo_merged.csv
│   └── fitness_users.csv               # dataset final (gerado por make_dataset.py)
├── make_dataset.py                     # gera o dataset de 100 utilizadores
├── data_holder.py                      # Data Holder: encrypt() e decrypt()
├── requirements.txt
└── README.md
```

Pastas criadas ao correr o programa (não devem ir para o Git):

- `keys/` – chaves secretas do Data Holder (**nunca partilhar**)
- `output/` – ficheiros cifrados enviados ao Data Analyzer

---

## 1. Preparar o ambiente (só na primeira vez)

O Pyfhel não tem versões pré-compiladas e é compilado durante a instalação, por isso
cada sistema precisa de um compilador de C++. Sigam a secção do vosso sistema
(**1A** Windows ou **1B** macOS) e depois o passo **1C**, que é igual para todos.

### 1A. Windows – usar o WSL

No Windows, compilar o Pyfhel obriga a instalar o compilador da Microsoft. Por isso
usamos o **WSL** (Linux dentro do Windows), onde a compilação funciona sem
configurações extra.

**Instalar o WSL.** Numa PowerShell **como administrador**:

```powershell
wsl --install
```

Reiniciar o computador. Na primeira vez que o Ubuntu abrir, pede para criar um
utilizador e uma password (são só do Linux).

> Se o WSL já estiver instalado, basta abrir o **Ubuntu** no menu Iniciar.

**Instalar as ferramentas.** No terminal do Ubuntu:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-dev build-essential cmake git
```

**Abrir o projeto no VS Code.**

1. Instalar no VS Code a extensão **WSL** (Microsoft).
2. No terminal do Ubuntu, ir até à pasta do projeto e abrir o VS Code:

   ```bash
   cd ~/<pasta do projeto>/code
   code .
   ```

   O VS Code abre ligado ao WSL (aparece **WSL: Ubuntu** no canto inferior esquerdo).

> **Onde pôr o projeto:** o ideal é clonar o repositório dentro do Linux
> (por exemplo em `~/sp-project`), porque é muito mais rápido. Também funciona a partir
> da pasta do Windows, que no WSL aparece em `/mnt/c/Users/<utilizador>/...`.

Comandos de Python no Ubuntu: `python3` (usado no passo 1C).

### 1B. macOS

> **Requisitos:** Mac com chip Apple (M1, M2, M3, …) e macOS 14 (Sonoma) ou mais
> recente. O TenSEAL só disponibiliza versões prontas para estes Macs; num Mac com
> processador Intel teria de ser compilado à mão, por isso nesse caso é melhor correr o
> projeto noutro computador do grupo.

**Ferramentas de compilação da Apple.** No Terminal:

```bash
xcode-select --install
```

(Se disser que já estão instaladas, está tudo bem.)

**Homebrew, Python 3.12 e CMake.** Se ainda não tiverem o [Homebrew](https://brew.sh),
instalem-no com o comando indicado no site. Depois:

```bash
brew install python@3.12 cmake
```

Usamos o Python 3.12 porque é a versão com que o projeto foi testado; versões muito
recentes (3.14) podem ainda não ser suportadas pelas bibliotecas.

**Abrir o projeto no VS Code:** abrir a pasta `code/` normalmente.

Comandos de Python no macOS: `python3.12` (usado no passo 1C).

> Se a instalação do Pyfhel der um erro relacionado com `MACOSX_DEPLOYMENT_TARGET`,
> corram antes `export MACOSX_DEPLOYMENT_TARGET=$(sw_vers -productVersion)` e repitam o
> `pip install`.

### 1C. Criar o ambiente virtual e instalar as dependências (todos)

Dentro da pasta `code/` (terminal do VS Code, do Ubuntu ou do macOS):

```bash
python3 -m venv .venv          # no macOS: python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

A instalação do **Pyfhel demora alguns minutos** (está a compilar a biblioteca SEAL em C++).
É normal ficar parado em `Building wheel for Pyfhel...`.

Para confirmar que ficou tudo instalado:

```bash
python -c "import tenseal, Pyfhel; print('OK')"
```

> No VS Code, escolher o interpretador `.venv` (`Ctrl+Shift+P` → *Python: Select Interpreter*).

---

## 2. Correr o programa

Sempre com o ambiente ativo (`source .venv/bin/activate`, aparece `(.venv)` no terminal).

### 2.1 Gerar o dataset (só é preciso uma vez)

```bash
python make_dataset.py data
```

Lê os três CSV reais de `data/` e cria `data/fitness_users.csv` com 100 utilizadores.
Como a semente aleatória é fixa, o resultado é sempre o mesmo.

### 2.2 Data Holder – cifrar os dados

```bash
python data_holder.py
```

Cifra o dataset com cada esquema e cria:

| Ficheiro | Para quem | Conteúdo |
|---|---|---|
| `output/enc_<esquema>.zip` | Data Analyzer | contexto público, `meta.json` e um vetor cifrado por atributo |
| `keys/<esquema>_secret.bin` | só o Data Holder | contexto com a chave secreta |

<!-- TODO: acrescentar os passos do Data Analyzer e do decrypt() quando estiverem feitos -->

---

## `.gitignore` recomendado

```
.venv/
keys/
output/
__pycache__/
```