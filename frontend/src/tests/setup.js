import '@testing-library/jest-dom';
import { afterEach } from 'vitest';
import { clearApiCache } from '../services/api';

// Each test mocks its own responses: never let one test's cached reply leak into the next.
afterEach(() => clearApiCache());
