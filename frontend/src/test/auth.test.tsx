import { describe, expect, it } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { LoginPage, RegisterPage, passwordSchema } from '../pages/Auth'
import { tokenStore } from '../lib/api'
import { json, renderTree, stubFetch, user } from './helpers'

describe('password policy', () => {
  it('requires length, upper, lower, digit and symbol', () => {
    for (const bad of ['short1!A', 'alllowercase1!', 'ALLUPPERCASE1!', 'NoDigitsHere!!', 'NoSymbols12345'])
      expect(passwordSchema.safeParse(bad).success).toBe(false)
    expect(passwordSchema.safeParse('Str0ng!Passw0rd').success).toBe(true)
  })
})

describe('LoginPage', () => {
  const page = (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<p>Home page</p>} />
    </Routes>
  )

  it('validates the form before calling the API', async () => {
    const { calls } = stubFetch([['POST', '/api/auth/refresh', () => json({ detail: 'none' }, 401)]])
    render(renderTree(page, '/login'))
    await userEvent.click(await screen.findByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter a valid email')).toBeInTheDocument()
    expect(screen.getByText('Password is required')).toBeInTheDocument()
    expect(calls.some((c) => c.url.includes('/auth/login'))).toBe(false)
  })

  it('shows the server error for bad credentials', async () => {
    stubFetch([
      ['POST', '/api/auth/refresh', () => json({ detail: 'none' }, 401)],
      ['POST', '/api/auth/login', () => json({ detail: 'Invalid email or password' }, 401)],
    ])
    render(renderTree(page, '/login'))
    await userEvent.type(await screen.findByLabelText('Email'), 'analyst@test.local')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password')
  })

  it('signs in and navigates home', async () => {
    tokenStore.set(null)
    stubFetch([
      ['POST', '/api/auth/refresh', () => json({ detail: 'none' }, 401)],
      ['POST', '/api/auth/login', () => json({ access_token: 'a1', user: user('ANALYST', ['data:explore']) })],
      ['GET', '/api/auth/me', () => json(user('ANALYST', ['data:explore']))],
    ])
    render(renderTree(page, '/login'))
    await userEvent.type(await screen.findByLabelText('Email'), 'analyst@test.local')
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ng!Passw0rd')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(screen.getByText('Home page')).toBeInTheDocument())
    expect(tokenStore.get()).toBe('a1')
  })
})

describe('RegisterPage', () => {
  const page = (
    <Routes>
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/" element={<p>Home page</p>} />
    </Routes>
  )
  const fill = async () => {
    await userEvent.type(await screen.findByLabelText(/^Full name/), 'Ada Analyst')
    await userEvent.type(screen.getByLabelText(/^Email/), 'ada@test.local')
    await userEvent.type(screen.getByLabelText(/^Password/), 'Str0ng!Passw0rd')
    await userEvent.type(screen.getByLabelText(/^Confirm password/), 'Str0ng!Passw0rd')
  }

  it('requires consent to the privacy notice before registering', async () => {
    const { calls } = stubFetch([['POST', '/api/auth/refresh', () => json({ detail: 'none' }, 401)]])
    render(renderTree(page, '/register'))
    await fill()
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('You must accept the privacy notice')).toBeInTheDocument()
    expect(calls.some((c) => c.url.includes('/auth/register'))).toBe(false)
    expect(screen.getByRole('link', { name: 'privacy notice' })).toHaveAttribute('href', '/privacy')
  })

  it('sends the recorded consent with the registration', async () => {
    tokenStore.set(null)
    let sent: any = null
    stubFetch([
      ['POST', '/api/auth/refresh', () => json({ detail: 'none' }, 401)],
      ['POST', '/api/auth/register', async (req: Request) => { sent = await req.json(); return json({ access_token: 'r1', user: user('ANALYST', ['data:explore']) }, 201) }],
      ['GET', '/api/auth/me', () => json(user('ANALYST', ['data:explore']))],
    ])
    render(renderTree(page, '/register'))
    await fill()
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    await waitFor(() => expect(screen.getByText('Home page')).toBeInTheDocument())
    expect(sent.accept_privacy).toBe(true)
  })
})
