const message = document.querySelector("#api-message");

fetch("/api/hello")
  .then((response) => {
    if (!response.ok) {
      throw new Error(`API request failed: ${response.status}`);
    }
    return response.json();
  })
  .then((data) => {
    message.textContent = data.message;
  })
  .catch(() => {
    message.textContent = "Could not reach the API.";
  });
