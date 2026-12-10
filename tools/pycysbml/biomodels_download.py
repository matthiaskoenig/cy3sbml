"""Download the curated BioModels into the model corpora of the `models` suite.

`BioModelsTest` reads every SBML file in `src/test/corpora/models/biomodels`.
Uses the same BioModels REST API as `org.cy3sbml.biomodel.BiomodelsQuery`, see
https://www.biomodels.org/docs/.

```bash
uv run --project tools python tools/pycysbml/biomodels_download.py
```
"""

from pathlib import Path

import httpx2

BIOMODELS_URL: str = "https://www.biomodels.org"
CURATED_QUERY: str = 'curationstatus:"Manually curated"'
TARGET_DIR: Path = (
    Path(__file__).parents[2] / "src" / "test" / "corpora" / "models" / "biomodels"
)
# BioModels returns at most 100 results per search page
PAGE_SIZE: int = 100
PAGE_ATTEMPTS: int = 5
TIMEOUT: float = 180.0


def create_client() -> httpx2.Client:
    """Create the HTTP client for the BioModels REST API.

    Returns:
        A client with the timeout of the downloads, which follows redirects.
    """
    return httpx2.Client(timeout=TIMEOUT, follow_redirects=True)


def search_page(client: httpx2.Client, offset: int) -> tuple[int, list[str]]:
    """Search one page of the manually curated BioModels.

    BioModels sometimes answers a page with no results and zero matches, so an
    empty page is retried before it is accepted.

    Args:
        client: HTTP client for the BioModels REST API.
        offset: index of the first result of the page.

    Returns:
        The total number of matches and the BioModels ids of the page.
    """
    for _ in range(PAGE_ATTEMPTS):
        response = client.get(
            f"{BIOMODELS_URL}/search",
            params={
                "query": CURATED_QUERY,
                "offset": offset,
                "numResults": PAGE_SIZE,
                "sort": "id-asc",
                "format": "json",
            },
        )
        response.raise_for_status()
        result = response.json()
        page: list[str] = [str(model["id"]) for model in result["models"]]
        if page:
            return int(result["matches"]), page
    raise RuntimeError(
        f"BioModels search returned no results at offset {offset} "
        f"after {PAGE_ATTEMPTS} attempts"
    )


def list_curated_models(client: httpx2.Client) -> list[str]:
    """List the ids of all manually curated BioModels.

    Args:
        client: HTTP client for the BioModels REST API.

    Returns:
        The BioModels ids, e.g. "BIOMD0000000001", in ascending order.
    """
    matches, model_ids = search_page(client, offset=0)
    while len(model_ids) < matches:
        _, page = search_page(client, offset=len(model_ids))
        model_ids.extend(page)
    if len(set(model_ids)) != matches:
        raise RuntimeError(
            f"BioModels search listed {len(set(model_ids))} models, expected {matches}"
        )
    return model_ids


def download_model(client: httpx2.Client, model_id: str, target_dir: Path) -> Path:
    """Download the SBML of a single BioModel.

    Args:
        client: HTTP client for the BioModels REST API.
        model_id: BioModels id of the model.
        target_dir: directory to write the SBML file to.

    Returns:
        The path of the written SBML file.
    """
    path = target_dir / f"{model_id}.xml"
    with client.stream(
        "GET",
        f"{BIOMODELS_URL}/model/download/{model_id}",
        params={"filename": f"{model_id}_url.xml"},
    ) as response:
        response.raise_for_status()
        with path.open("wb") as f_sbml:
            for chunk in response.iter_bytes(chunk_size=64 * 1024):
                f_sbml.write(chunk)
    return path


def download_models(
    client: httpx2.Client, model_ids: list[str], target_dir: Path
) -> list[Path]:
    """Download the SBML of the given BioModels.

    Args:
        client: HTTP client for the BioModels REST API.
        model_ids: BioModels ids of the models.
        target_dir: directory to write the SBML files to.

    Returns:
        The paths of the written SBML files.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for k, model_id in enumerate(model_ids, start=1):
        path = download_model(client, model_id, target_dir=target_dir)
        print(f"[{k}/{len(model_ids)}] {model_id} -> {path}")
        paths.append(path)
    return paths


if __name__ == "__main__":
    with create_client() as http_client:
        download_models(
            http_client,
            model_ids=list_curated_models(http_client),
            target_dir=TARGET_DIR,
        )
