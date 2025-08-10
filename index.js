const form = document.getElementById("sendForm");

form.addEventListener("submit", (e) => {
  e.preventDefault();

  const username = form.username.value.trim();
  const message = form.message.value.trim();

  if (username.length < 3) {
    alert("Your nickname must be at least 3 characters long.");
    return;
  }

  if (message.length < 3) {
    alert("Message must be at least 3 characters long.");
    return;
  }

  alert("Message was sent");
});
