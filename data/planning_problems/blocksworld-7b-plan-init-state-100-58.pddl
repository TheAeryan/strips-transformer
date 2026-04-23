

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b7)
(on b2 b5)
(on b3 b6)
(on b4 b1)
(ontable b5)
(on b6 b2)
(ontable b7)
(clear b3)
(clear b4)
)

(:goal
(and
(on b1 b4)
(on b2 b6)
(on b4 b5)
(on b5 b2)
(on b6 b3)
(on b7 b1))
)
)


