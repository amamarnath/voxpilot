def remember(repo, customer, language, consent):
    return repo.remember(customer, language, consent)


def forget(repo, customer):
    repo.forget(customer)
